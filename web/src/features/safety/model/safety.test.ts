import { describe, expect, it } from "vitest";

import { ApiError } from "@/shared/api";

import { blockedOn, reportReasons, safetyErrorMessage } from "./safety";

const error = (status: number, code: string) =>
  new ApiError({ type: "about:blank", title: code, status, detail: code, instance: "/x", code } as ConstructorParameters<typeof ApiError>[0]);

describe("safety model", () => {
  it("only offers unsafe driving about a driver", () => {
    expect(reportReasons("driver").map((r) => r.value)).toContain("unsafe_driving");
    expect(reportReasons(undefined).map((r) => r.value)).toContain("unsafe_driving");
    expect(reportReasons("rider").map((r) => r.value)).toEqual(["no_show", "harassment", "inappropriate", "other"]);
  });

  it("explains failures", () => {
    expect(safetyErrorMessage(error(404, "user_not_found"), "Liam", "block")).toBe("We couldn't find Liam's account.");
    expect(safetyErrorMessage(error(422, "cannot_report_self"), "Liam", "report")).toBe("You can't report yourself.");
    expect(safetyErrorMessage(error(500, "unexpected_error"), "Liam", "block")).toBe("We couldn't block Liam. Try again.");
    expect(safetyErrorMessage(error(0, "network_error"), "Liam", "report")).toBe("We couldn't send your report. Try again.");
  });

  it("says when someone was blocked", () => {
    expect(blockedOn(new Date(2026, 11, 4, 9).toISOString())).toBe("Blocked Dec 4");
  });
});
