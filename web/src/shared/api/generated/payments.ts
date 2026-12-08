// Generated from contracts/openapi/payments.json by `npm run api:generate`. Do not edit.

export interface paths {
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/earnings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * My earnings
         * @description Totals for the logged-in driver: pending and settled amounts, trip and seat counts, the next payout and earnings per week. Only your own earnings; a student who has never driven gets zeros.
         */
        get: operations["my_earnings_earnings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/earnings/trips": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * My earnings per trip
         * @description One row per completed trip with charges, most recent first, paged with `cursor`.
         */
        get: operations["my_earnings_trips_earnings_trips_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/methods/{payment_method_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove a card
         * @description Detaches the card from the rider's Stripe customer. Refused while the rider has an upcoming accepted ride, since its hold needs a card: add a new card to replace it instead (#464).
         */
        delete: operations["remove_card_methods__payment_method_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/quotes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Price a rider's share
         * @description The rider's estimated cost for travelling `distanceMeters` in the car: $0.45 per km, rounded to the nearest 5 cents, with a $2.00 minimum, plus a one-line explanation. The quote shown when requesting is the amount charged unless the trip changes.
         */
        post: operations["quote_internal_quotes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/quotes/batch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Price a rider's share of several trips
         * @description The same as `POST /internal/quotes`, for up to 100 distances in one call: one quote per distance, in the same order. Search uses it to price every matching trip at once instead of one call per trip (#192).
         */
        post: operations["quote_batch_internal_quotes_batch_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/customers/{user_id}/card": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Does this rider have a card?
         * @description For Trips: a rider needs a saved card before requesting a seat.
         */
        get: operations["card_status_internal_customers__user_id__card_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/setup-intent": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start adding a card
         * @description Creates a Stripe SetupIntent for the logged-in rider (and their Stripe customer, the first time). The frontend passes `clientSecret` to Stripe Elements.
         */
        post: operations["create_setup_intent_setup_intent_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/methods": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * My saved cards
         * @description Brand, last 4 digits and expiry only. An empty list means no card yet. Read from Stripe, not a copy in our database, so a card is listed as soon as `stripe.confirmCardSetup` succeeds: the frontend refetches this right after it and shows a saving state until it returns.
         */
        get: operations["payment_methods_methods_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** CardStatus */
        CardStatus: {
            /**
             * Userid
             * Format: uuid
             */
            userId: string;
            /** Hascard */
            hasCard: boolean;
        };
        /**
         * Earnings
         * @description A driver's earnings for the earnings page (#166). Simulated payouts (#165): no real
         *     money moves. Refunded trips are left out.
         */
        Earnings: {
            period: components["schemas"]["EarningsPeriod"];
            /**
             * Currency
             * @default CAD
             * @constant
             */
            currency: "CAD";
            /**
             * Totalcents
             * @description Pending plus settled.
             */
            totalCents: number;
            /**
             * Pendingcents
             * @description Captured, not paid out yet.
             */
            pendingCents: number;
            /**
             * Settledcents
             * @description Paid out by the weekly settlement (#165).
             */
            settledCents: number;
            /**
             * Tripcount
             * @description Completed trips with at least one charge.
             */
            tripCount: number;
            /**
             * Seatcount
             * @description Rider seats charged on those trips.
             */
            seatCount: number;
            /** Pendingtripcount */
            pendingTripCount: number;
            /**
             * Nextpayouton
             * @description When the pending amount is paid out; null if nothing is pending.
             */
            nextPayoutOn: string | null;
            /**
             * Weeks
             * @description Earnings per week in the period, oldest first, for the chart. Weeks with nothing earned are included as 0.
             */
            weeks: components["schemas"]["EarningsWeek"][];
        };
        /** EarningsPeriod */
        EarningsPeriod: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "term" | "all";
            /**
             * Label
             * @example Fall term 2026
             */
            label: string;
            /**
             * Startson
             * @description Null for all time.
             */
            startsOn: string | null;
            /**
             * Endson
             * @description Null for all time.
             */
            endsOn: string | null;
        };
        /** EarningsTrip */
        EarningsTrip: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            /**
             * Departureat
             * Format: date-time
             */
            departureAt: string;
            /**
             * Direction
             * @enum {string}
             */
            direction: "to_campus" | "from_campus";
            /**
             * Ridercount
             * @description Riders charged on this trip, no-shows included.
             */
            riderCount: number;
            /** Amountcents */
            amountCents: number;
            /**
             * Status
             * @enum {string}
             */
            status: "pending" | "settled";
            /**
             * Settleson
             * @description Pending trips only.
             */
            settlesOn: string | null;
        };
        /** EarningsTrips */
        EarningsTrips: {
            /**
             * Items
             * @description Most recent first.
             */
            items: components["schemas"]["EarningsTrip"][];
            /**
             * Nextcursor
             * @description Pass as `cursor` for the next page; null at the end.
             */
            nextCursor: string | null;
        };
        /** EarningsWeek */
        EarningsWeek: {
            /**
             * Weekstart
             * Format: date
             * @description The Monday the week starts on (Winnipeg time).
             */
            weekStart: string;
            /** Amountcents */
            amountCents: number;
        };
        /** HealthOut */
        HealthOut: {
            /**
             * Status
             * @constant
             */
            status: "ok";
            /** Service */
            service: string;
        };
        /** InvalidFieldOut */
        InvalidFieldOut: {
            /** Field */
            field: string;
            /** Message */
            message: string;
        };
        /**
         * PaymentMethod
         * @description A saved card. Only what's needed to recognise it.
         */
        PaymentMethod: {
            /**
             * Id
             * @description Stripe's payment method ID.
             * @example pm_1Nx…
             */
            id: string;
            /**
             * Brand
             * @example visa
             */
            brand: string;
            /**
             * Last4
             * @example 4242
             */
            last4: string;
            /**
             * Expmonth
             * @example 12
             */
            expMonth: number;
            /**
             * Expyear
             * @example 2030
             */
            expYear: number;
            /**
             * Isdefault
             * @description The card holds are placed on: the most recently added one. Adding a card replaces the old one; a card can be removed with `DELETE /methods/{id}` (#464).
             */
            isDefault: boolean;
        };
        /**
         * Problem
         * @description Every error response (RFC 9457 Problem Details, `application/problem+json`).
         */
        Problem: {
            /**
             * Type
             * @default about:blank
             */
            type: string;
            /** Title */
            title: string;
            /** Status */
            status: number;
            /** Detail */
            detail: string;
            /** Instance */
            instance: string;
            /**
             * Code
             * @description Stable error name.
             */
            code: string;
            /** Requestid */
            requestId?: string | null;
            /** Errors */
            errors?: components["schemas"]["InvalidFieldOut"][] | null;
        };
        /** Quote */
        Quote: {
            /**
             * Amountcents
             * @description $0.45 per km, rounded to the nearest 5 cents, at least $2.00.
             * @example 420
             */
            amountCents: number;
            /**
             * Currency
             * @default CAD
             * @constant
             */
            currency: "CAD";
            /**
             * Explanation
             * @description One line for the rider.
             * @example 9.3 km at $0.45/km
             */
            explanation: string;
        };
        /** QuoteBatch */
        QuoteBatch: {
            /**
             * Quotes
             * @description One quote per distance, in the same order.
             */
            quotes: components["schemas"]["Quote"][];
        };
        /** QuoteBatchRequest */
        QuoteBatchRequest: {
            /**
             * Distancesmeters
             * @description How far the rider would travel in each car, one per trip.
             * @example [
             *       9300,
             *       4100
             *     ]
             */
            distancesMeters: number[];
        };
        /** QuoteRequest */
        QuoteRequest: {
            /**
             * Distancemeters
             * @description How far the rider travels in the car.
             * @example 9300
             */
            distanceMeters: number;
        };
        /** SetupIntent */
        SetupIntent: {
            /**
             * Clientsecret
             * @description Pass to Stripe Elements (`stripe.confirmCardSetup`). Card details go straight to Stripe and never reach our servers.
             * @example seti_1Nx…_secret_…
             */
            clientSecret: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthOut"];
                };
            };
        };
    };
    my_earnings_earnings_get: {
        parameters: {
            query?: {
                /** @description This term (Fall 2026, from Payments' settings) or all time. */
                period?: "term" | "all";
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Earnings"];
                };
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/earnings",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/earnings",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    my_earnings_trips_earnings_trips_get: {
        parameters: {
            query?: {
                /** @description This term (Fall 2026, from Payments' settings) or all time. */
                period?: "term" | "all";
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EarningsTrips"];
                };
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/earnings/trips",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/earnings/trips",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    remove_card_methods__payment_method_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                payment_method_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/methods/{payment_method_id}",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description No card with this ID on your account (code `card_not_found`) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Not Found",
                     *       "status": 404,
                     *       "detail": "No card with this ID on your account",
                     *       "instance": "/methods/{payment_method_id}",
                     *       "code": "card_not_found",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description You have an upcoming accepted ride; add a new card to replace this one instead (code `card_in_use`) */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Conflict",
                     *       "status": 409,
                     *       "detail": "You have an upcoming accepted ride; add a new card to replace this one instead",
                     *       "instance": "/methods/{payment_method_id}",
                     *       "code": "card_in_use",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/methods/{payment_method_id}",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Stripe can't be reached right now (code `payments_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "Stripe can't be reached right now",
                     *       "instance": "/methods/{payment_method_id}",
                     *       "code": "payments_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    quote_internal_quotes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QuoteRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Quote"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/quotes",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    quote_batch_internal_quotes_batch_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QuoteBatchRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteBatch"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/quotes/batch",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    card_status_internal_customers__user_id__card_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CardStatus"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/customers/{user_id}/card",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    create_setup_intent_setup_intent_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SetupIntent"];
                };
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/setup-intent",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Stripe can't be reached right now (code `payments_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "Stripe can't be reached right now",
                     *       "instance": "/setup-intent",
                     *       "code": "payments_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    payment_methods_methods_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PaymentMethod"][];
                };
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/methods",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Stripe can't be reached right now (code `payments_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "Stripe can't be reached right now",
                     *       "instance": "/methods",
                     *       "code": "payments_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
}
