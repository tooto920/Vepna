"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { NAV_ITEMS } from "@/components/shell/site-header";

/**
 * Mobile navigation disclosure.
 * - 44×44 trigger, aria-expanded/aria-controls wired
 * - closes on Escape (focus returns to the trigger) and on link activation
 */
export function MobileNav() {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const menuId = "mobile-menu";

  return (
    <div className="lg:hidden">
      <button
        ref={triggerRef}
        type="button"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label={open ? "Zavřít nabídku" : "Otevřít nabídku"}
        onClick={() => setOpen((value) => !value)}
        className="inline-flex size-11 items-center justify-center rounded-sm text-ink-700 transition-colors duration-(--duration-fast) ease-(--ease-swift) hover:bg-surface-sunken hover:text-ink-900"
      >
        {open ? (
          <svg
            aria-hidden="true"
            viewBox="0 0 20 20"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
            className="size-5"
          >
            <path d="m5 5 10 10M15 5 5 15" />
          </svg>
        ) : (
          <svg
            aria-hidden="true"
            viewBox="0 0 20 20"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
            className="size-5"
          >
            <path d="M3 6h14M3 10h14M3 14h14" />
          </svg>
        )}
      </button>

      {open ? (
        <div
          id={menuId}
          className="absolute inset-x-0 top-full border-b border-line bg-surface shadow-md lg:hidden"
        >
          <nav aria-label="Mobilní navigace">
            <ul className="container-page flex flex-col py-2">
              {NAV_ITEMS.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={() => setOpen(false)}
                    className="-mx-3 my-0.5 inline-flex min-h-11 w-[calc(100%+1.5rem)] items-center rounded-sm px-3 text-body font-medium text-ink-700 transition-colors duration-(--duration-fast) ease-(--ease-swift) hover:bg-surface-sunken hover:text-ink-900"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      ) : null}
    </div>
  );
}
