"use client";

interface SessionExpiredBannerProps {
  visible: boolean;
  canReupload: boolean;
  isLoading: boolean;
  onReupload: () => void;
}

export function SessionExpiredBanner({
  visible,
  canReupload,
  isLoading,
  onReupload,
}: SessionExpiredBannerProps) {
  if (!visible) return null;

  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-[4px] border border-warn bg-surface px-4 py-3 text-sm text-ink"
    >
      <span>
        Sesi berakhir karena tidak aktif. Unggah ulang berkas yang sama?
      </span>
      {canReupload ? (
        <button
          type="button"
          disabled={isLoading}
          onClick={onReupload}
          className="rounded-[4px] border border-accent bg-accent px-3 py-1.5 text-xs font-medium text-accent-ink hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
        >
          {isLoading ? "Mengunggah..." : "Unggah ulang"}
        </button>
      ) : null}
    </div>
  );
}
