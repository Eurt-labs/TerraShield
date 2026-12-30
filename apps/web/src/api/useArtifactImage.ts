import { useEffect, useState } from "react";
import { fetchArtifactBlob } from "./client";
import type { UserRole } from "./types";

/**
 * Fetches an authenticated artifact image using X-Demo-Role headers and exposes
 * a revocable object URL so preview PNGs never leak roles or tokens into URLs.
 */
export function useArtifactImage(
  downloadUrl: string | undefined,
  role: UserRole,
): { src: string | null; loading: boolean; error: string | null } {
  const [src, setSrc] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!downloadUrl) {
      setSrc(null);
      setLoading(false);
      setError(null);
      return;
    }
    let active = true;
    let objectUrl: string | null = null;
    setLoading(true);
    setError(null);

    void fetchArtifactBlob(downloadUrl, role)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setSrc(objectUrl);
      })
      .catch((err) => {
        if (!active) return;
        setSrc(null);
        setError(err instanceof Error ? err.message : "Failed to load image layer.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [downloadUrl, role]);

  return { src, loading, error };
}

export async function triggerArtifactDownload(
  downloadUrl: string,
  filename: string,
  role: UserRole,
): Promise<void> {
  const blob = await fetchArtifactBlob(downloadUrl, role);
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}
