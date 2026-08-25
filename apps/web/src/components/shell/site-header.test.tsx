import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SiteHeader } from "@/components/shell/site-header";

describe("SiteHeader", () => {
  it("renders the brand link and a labelled main navigation", () => {
    render(<SiteHeader />);
    expect(
      screen.getByRole("link", { name: "Vepna — domovská stránka" }),
    ).toHaveAttribute("href", "/");
    expect(
      screen.getByRole("navigation", { name: "Hlavní navigace" }),
    ).toBeInTheDocument();
    // Every nav item links somewhere real.
    const desktopNav = screen.getByRole("navigation", {
      name: "Hlavní navigace",
    });
    for (const label of ["Platforma", "Pro školy", "Bezpečnost"]) {
      expect(within(desktopNav).getByRole("link", { name: label })).toHaveAttribute(
        "href",
        `/#${label === "Platforma" ? "platforma" : label === "Pro školy" ? "pro-skoly" : "bezpecnost"}`,
      );
    }
  });

  it("status page is reachable from both the nav and the CTA button", () => {
    render(<SiteHeader />);
    const statusLinks = screen.getAllByRole("link", {
      name: "Stav systému",
    });
    expect(statusLinks.length).toBeGreaterThanOrEqual(2);
    for (const link of statusLinks) {
      expect(link).toHaveAttribute("href", "/status");
    }
  });
});

describe("MobileNav", () => {
  it("is collapsed by default with correct aria state", () => {
    render(<SiteHeader />);
    const trigger = screen.getByRole("button", { name: "Otevřít nabídku" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("navigation", { name: "Mobilní navigace" })).not
      .toBeInTheDocument();
  });

  it("opens on click, exposes links, closes after activation", async () => {
    render(<SiteHeader />);
    await userEvent.click(screen.getByRole("button", { name: "Otevřít nabídku" }));
    const mobileNav = screen.getByRole("navigation", {
      name: "Mobilní navigace",
    });
    expect(mobileNav).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zavřít nabídku" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );

    await userEvent.click(
      within(mobileNav).getByRole("link", { name: "Pro školy" }),
    );
    expect(
      screen.queryByRole("navigation", { name: "Mobilní navigace" }),
    ).not.toBeInTheDocument();
  });

  it("closes on Escape and returns focus to the trigger", async () => {
    render(<SiteHeader />);
    const trigger = screen.getByRole("button", { name: "Otevřít nabídku" });
    await userEvent.click(trigger);
    await userEvent.keyboard("{Escape}");
    expect(
      screen.queryByRole("navigation", { name: "Mobilní navigace" }),
    ).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });
});

