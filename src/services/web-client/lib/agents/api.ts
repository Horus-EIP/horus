import { apiClient } from "@/lib/api-client";

export interface Agent {
  id: string;
  name: string;
  skills: string[];
  status: string;
  last_heartbeat: string;
  description: string;
  created_at: string;
}

export interface RegisterAgentPayload {
  name: string;
  skills: string[];
  description: string;
}

export interface RegisterAgentResponse {
  message: string;
  agent_id: string;
  api_key: string;
}

export interface RegenerateApiKeyResponse {
  message: string;
  agent_id: string;
  api_key: string;
}

export interface AgentResponse<T = void> {
  ok: boolean;
  data?: T;
  error?: string;
  /** True when the underlying request was aborted (navigation or timeout). */
  aborted?: boolean;
}

export const agentApi = {
  async getAgents(options?: {
    signal?: AbortSignal;
  }): Promise<AgentResponse<Agent[]>> {
    const response = await apiClient.get<Agent[]>("/agents/details", {
      retry: 1,
      signal: options?.signal,
    });

    if (!response.ok || !response.data) {
      return {
        ok: false,
        error: response.error || "Failed to fetch agents",
        aborted: response.aborted,
      };
    }

    return {
      ok: true,
      data: response.data,
    };
  },

  async getAgent(agentId: string): Promise<AgentResponse<Agent>> {
    const response = await apiClient.get<Agent>(`/agents/details/${agentId}`, {
      retry: 1,
    });

    if (!response.ok || !response.data) {
      return {
        ok: false,
        error: response.error || "Failed to fetch agent details",
      };
    }

    return {
      ok: true,
      data: response.data,
    };
  },

  async registerAgent(
    payload: RegisterAgentPayload,
  ): Promise<AgentResponse<RegisterAgentResponse>> {
    const response = await apiClient.post<RegisterAgentResponse>(
      "/agents/register",
      payload,
      { retry: 1 },
    );

    if (!response.ok || !response.data) {
      return {
        ok: false,
        error: response.error || "Failed to register agent",
      };
    }

    return {
      ok: true,
      data: response.data,
    };
  },

  async regenerateApiKey(
    agentId: string,
  ): Promise<AgentResponse<RegenerateApiKeyResponse>> {
    const response = await apiClient.post<RegenerateApiKeyResponse>(
      `/agents/regenerate-key/${agentId}`,
      undefined,
      { retry: 1 },
    );

    if (!response.ok || !response.data) {
      return {
        ok: false,
        error: response.error || "Failed to regenerate API key",
      };
    }

    return {
      ok: true,
      data: response.data,
    };
  },

  async deleteAgent(agentId: string): Promise<AgentResponse<void>> {
    const response = await apiClient.delete<void>(
      `/agents/unregister/${agentId}`,
      { retry: 1 },
    );

    if (!response.ok) {
      return {
        ok: false,
        error: response.error || "Failed to delete agent",
      };
    }

    return { ok: true };
  },
};
