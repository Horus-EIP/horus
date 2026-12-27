import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ConversationSidebar } from "@/components/chat/conversation-sidebar";

describe("regression F24 conversation oversight", () => {
  it("shows the owner of a listed conversation", () => {
    render(
      <ConversationSidebar
        conversations={[
          {
            id: 7,
            name: "Budget discussion",
            owner_username: "alice",
            created_at: "2026-01-01T00:00:00Z",
            modified_at: "2026-01-01T00:00:00Z",
          },
        ]}
        selectedId=""
        searchTerm=""
        onSearchChange={vi.fn()}
        onSelect={vi.fn()}
        onNewChat={vi.fn()}
        onDelete={vi.fn()}
        canDelete={() => true}
        isLoading={false}
        onRefresh={vi.fn()}
      />
    );

    expect(screen.getByText("Budget discussion")).toBeInTheDocument();
    expect(screen.getByText(/alice/)).toBeInTheDocument();
  });

  it("can filter by owner and shows a fallback for an orphaned conversation", () => {
    const { rerender } = render(
      <ConversationSidebar
        conversations={[
          { id: 7, name: "Budget", owner_username: "alice", created_at: "", modified_at: "" },
          { id: 8, name: "Orphan", owner_username: null, created_at: "", modified_at: "" },
        ]}
        selectedId=""
        searchTerm="ALICE"
        onSearchChange={vi.fn()}
        onSelect={vi.fn()}
        onNewChat={vi.fn()}
        onDelete={vi.fn()}
        canDelete={() => true}
        isLoading={false}
        onRefresh={vi.fn()}
      />
    );

    expect(screen.getByText("Budget")).toBeInTheDocument();
    expect(screen.queryByText("Orphan")).not.toBeInTheDocument();

    rerender(
      <ConversationSidebar
        conversations={[
          { id: 8, name: "Orphan", owner_username: null, created_at: "", modified_at: "" },
        ]}
        selectedId=""
        searchTerm=""
        onSearchChange={vi.fn()}
        onSelect={vi.fn()}
        onNewChat={vi.fn()}
        onDelete={vi.fn()}
        canDelete={() => true}
        isLoading={false}
        onRefresh={vi.fn()}
      />
    );
    expect(screen.getByText("Owner: Unknown")).toBeInTheDocument();
  });
});
