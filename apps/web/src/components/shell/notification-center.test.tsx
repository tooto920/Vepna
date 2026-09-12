import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NotificationCenter } from "@/components/shell/notification-center";
import { apiClient } from "@/lib/api-client";
import type { ApiNotification } from "@/lib/api-client";

const unreadNotification: ApiNotification = {
  id: "notification-1",
  type: "ASSIGNMENT_PUBLISHED",
  title: "Nové zadání: Datové typy",
  body: "Ve vaší třídě bylo publikováno nové zadání.",
  related_entity_type: "ASSIGNMENT",
  related_entity_id: "assignment-1",
  created_at: new Date().toISOString(),
  read_at: null,
};

function mockNotifications(notifications: ApiNotification[], unreadCount: number) {
  vi.spyOn(apiClient, "getNotificationUnreadCount").mockResolvedValue({
    unread_count: unreadCount,
  });
  vi.spyOn(apiClient, "getNotifications").mockResolvedValue(notifications);
}

describe("NotificationCenter", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows the unread count on the notification bell", async () => {
    mockNotifications([], 3);

    render(<NotificationCenter />);

    expect(
      await screen.findByRole("button", { name: "Oznámení, nepřečtených: 3" }),
    ).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("opens an accessible panel and shows the empty state", async () => {
    mockNotifications([], 0);
    render(<NotificationCenter />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Oznámení, žádná nepřečtená" }),
    );

    expect(await screen.findByRole("region", { name: "Oznámení" })).toBeInTheDocument();
    expect(await screen.findByText("Zatím bez oznámení")).toBeInTheDocument();
  });

  it("loads recent notifications when the panel opens", async () => {
    mockNotifications([unreadNotification], 1);
    render(<NotificationCenter />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Oznámení, nepřečtených: 1" }),
    );

    expect(await screen.findByText(unreadNotification.title)).toBeInTheDocument();
    expect(screen.getByText("Nové")).toBeInTheDocument();
  });

  it("marks one notification as read", async () => {
    mockNotifications([unreadNotification], 1);
    const updated = { ...unreadNotification, read_at: new Date().toISOString() };
    const markRead = vi.spyOn(apiClient, "markNotificationRead").mockResolvedValue(updated);
    render(<NotificationCenter />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Oznámení, nepřečtených: 1" }),
    );

    await userEvent.click(
      await screen.findByRole("button", {
        name: `Označit „${unreadNotification.title}“ jako přečtené`,
      }),
    );

    await waitFor(() => expect(markRead).toHaveBeenCalledWith(unreadNotification.id));
    expect(
      screen.getByRole("button", { name: "Oznámení, žádná nepřečtená" }),
    ).toBeInTheDocument();
  });

  it("marks every notification as read", async () => {
    const second = { ...unreadNotification, id: "notification-2", title: "Další zadání" };
    mockNotifications([unreadNotification, second], 2);
    const markAll = vi.spyOn(apiClient, "markAllNotificationsRead").mockResolvedValue(undefined);
    render(<NotificationCenter />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Oznámení, nepřečtených: 2" }),
    );

    await userEvent.click(await screen.findByRole("button", { name: "Přečíst vše" }));

    await waitFor(() => expect(markAll).toHaveBeenCalledOnce());
    expect(screen.getByText("Vše je přečtené")).toBeInTheDocument();
  });
});
