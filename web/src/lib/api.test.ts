import { afterEach, describe, expect, it, vi } from "vitest";
import { checkHealth, createSampleDataset } from "@/lib/api";
import { ApiError } from "@/lib/errors";

describe("api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("parses JSON success responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ status: "ok", version: "1.0.0" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    const res = await checkHealth();
    expect(res).toEqual({ status: "ok", version: "1.0.0" });
  });

  it("maps standard API error envelope to ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "DATASET_NOT_FOUND",
              message: "Sesi data berakhir.",
              details: { id: "abc" },
            },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    await expect(createSampleDataset()).rejects.toMatchObject({
      name: "ApiError",
      code: "DATASET_NOT_FOUND",
      message: "Sesi data berakhir.",
      status: 404,
      details: { id: "abc" },
    });
  });

  it("maps network failures to NETWORK_ERROR", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    );
    try {
      await checkHealth();
      expect.unreachable();
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).code).toBe("NETWORK_ERROR");
      expect((err as ApiError).status).toBe(0);
    }
  });

  it("maps non-JSON error responses to UNEXPECTED_RESPONSE", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response("<html>502 Bad Gateway</html>", { status: 502 }),
        ),
    );
    await expect(checkHealth()).rejects.toMatchObject({
      code: "UNEXPECTED_RESPONSE",
      status: 502,
    });
  });
});
