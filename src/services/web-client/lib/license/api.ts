"use client";

import { apiClient } from "@/lib/api-client";
import type { ApiResponse } from "@/lib/api-client";

export interface LicenseUploadResponse {
  message: string;
  state: string;
}

export type LicenseMode = "production" | "development" | "test";

export interface LicenseInfo {
  site_id: string;
  state: string;
  reason: string | null;
  license: LicenseSummary | null;
  active_user_count?: number;
  is_capped?: boolean;
  /** HORUS_LICENSE_MODE as MAS reports it; older servers omit it. */
  mode?: LicenseMode | null;
}

export interface LicenseSummary {
  license_id: string;
  license_type: string;
  customer_id: string;
  customer_name: string;
  site_ids: string[];
  tier: string;
  user_cap: number | null;
  issued_at: string;
  valid_from: string;
  valid_until: string;
  grace_days: number;
  features: string[];
}

/** True when MAS runs the built-in Development licence (nothing is enforced). */
export function isDevelopmentLicense(
  info: LicenseInfo | null | undefined,
): boolean {
  if (!info) return false;
  return (
    info.mode === "development" || info.license?.license_type === "development"
  );
}

export const licenseApi = {
  async getLicenseInfo(): Promise<ApiResponse<LicenseInfo>> {
    return apiClient.get<LicenseInfo>("/license/status");
  },

  async uploadLicense(file: File): Promise<ApiResponse<LicenseUploadResponse>> {
    const formData = new FormData();
    formData.append("file", file);
    return apiClient.postMultipart<LicenseUploadResponse>(
      "/license/upload",
      formData,
    );
  },
};
