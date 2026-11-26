import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { UploadZone } from "@/features/upload/UploadZone";

describe("UploadZone", () => {
  it("rejects non-csv extension without calling onSelectFile", () => {
    const onSelectFile = vi.fn();
    render(
      <UploadZone
        isUploading={false}
        error={null}
        onSelectFile={onSelectFile}
        onUseSample={vi.fn()}
      />,
    );

    const input = screen.getByLabelText("Pilih berkas CSV") as HTMLInputElement;
    const badFile = new File(["hello"], "laporan.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    fireEvent.change(input, { target: { files: [badFile] } });

    expect(onSelectFile).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toContain(
      "Format berkas harus CSV",
    );
  });

  it("rejects files over 10 MB without calling onSelectFile", () => {
    const onSelectFile = vi.fn();
    render(
      <UploadZone
        isUploading={false}
        error={null}
        onSelectFile={onSelectFile}
        onUseSample={vi.fn()}
      />,
    );

    const input = screen.getByLabelText("Pilih berkas CSV") as HTMLInputElement;
    const bigFile = new File(["a"], "besar.csv", { type: "text/csv" });
    Object.defineProperty(bigFile, "size", { value: 10 * 1024 * 1024 + 1 });
    fireEvent.change(input, { target: { files: [bigFile] } });

    expect(onSelectFile).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toContain("10 MB");
  });

  it("triggers onUseSample when clicking primary CTA", () => {
    const onUseSample = vi.fn();
    render(
      <UploadZone
        isUploading={false}
        error={null}
        onSelectFile={vi.fn()}
        onUseSample={onUseSample}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Pakai data contoh" }));
    expect(onUseSample).toHaveBeenCalledTimes(1);
  });
});
