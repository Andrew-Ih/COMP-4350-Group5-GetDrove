"""Use cases for email verification (#5): verifying a link, and sending a new one.

Verifying also logs the student in (#474, ADR 0028): the link proves they own the
email, so they don't have to type their password straight after.
"""

from accounts.application.login import LoginResult
from accounts.application.ports import AccessTokenIssuer, Clock, UnitOfWork
from accounts.domain.email import Email
from accounts.domain.errors import InvalidVerificationTokenError
from accounts.domain.refresh_token import RefreshToken
from accounts.domain.user import User
from accounts.domain.verification import VerificationToken, hash_token
from common_web import InvalidInputError
from events.catalog import VerificationEmailRequested


async def issue_verification_token(uow: UnitOfWork, user: User, clock: Clock) -> str:
    """Saves a new 24-hour token for ``user`` and returns the token for the email's link.
    Shared by sign-up (#4) and resend. The caller publishes the event and commits."""
    token, link_token = VerificationToken.issue(user.id, clock.now())
    await uow.verification_tokens.add(token)
    return link_token


class VerifyEmail:
    """POST /auth/verify: 200 with tokens, as for logging in, or 400 invalid_token (unknown or
    used), or 410 token_expired.

    The link works once, for 24 hours, and only ever goes to the student's own inbox, so
    using it is as good as their password for starting a session.
    """

    def __init__(self, uow: UnitOfWork, tokens: AccessTokenIssuer, clock: Clock) -> None:
        self._uow = uow
        self._tokens = tokens
        self._clock = clock

    async def __call__(self, token: str) -> LoginResult:
        async with self._uow as uow:
            saved = await uow.verification_tokens.get_by_hash(hash_token(token))
            if saved is None:
                raise InvalidVerificationTokenError("This verification link isn't valid.")
            now = self._clock.now()
            saved.consume(now)  # 400 if already used, 410 if expired
            await uow.verification_tokens.save(saved)

            user = await uow.users.get(saved.user_id)
            if user is None:  # the account was deleted after the link was sent
                raise InvalidVerificationTokenError("This verification link isn't valid.")
            if not user.email_verified:
                user.email_verified_at = now
                await uow.users.save(user)

            refresh, cookie_token = RefreshToken.issue(user.id, now)
            await uow.refresh_tokens.add(refresh)
            await uow.commit()

        return LoginResult(
            access_token=self._tokens.issue(user, now),
            expires_in=int(self._tokens.lifetime.total_seconds()),
            refresh_token=cookie_token,
        )


class ResendVerification:
    """POST /auth/resend-verification: always 202.

    Unknown, already-verified and invalid emails quietly do nothing, so the endpoint can't
    be used to find out who has an account. Otherwise older links stop working, a new one
    is issued, and Notifications is asked to email it.
    """

    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def __call__(self, email: str) -> None:
        try:
            parsed = Email.parse(email)
        except InvalidInputError:
            return

        async with self._uow as uow:
            user = await uow.users.get_by_email(parsed)
            if user is None or user.email_verified:
                return
            await uow.verification_tokens.consume_active_for_user(user.id, self._clock.now())
            link_token = await issue_verification_token(uow, user, self._clock)
            await uow.events.publish(
                VerificationEmailRequested(
                    user_id=user.id,
                    email=user.email.value,
                    first_name=user.first_name,
                    verification_token=link_token,
                )
            )
            await uow.commit()
