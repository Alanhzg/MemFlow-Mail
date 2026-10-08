import type { SVGProps } from "react";

export type IconName =
  | "account" | "inbox" | "mail" | "approval" | "calendar" | "memory" | "trace"
  | "search" | "refresh" | "sync" | "arrow" | "clock" | "risk" | "tasks"
  | "chevronLeft" | "chevronRight" | "sparkle" | "settings" | "check";

const paths: Record<IconName, React.ReactNode> = {
  account: <><path d="M4 6.5 12 12l8-5.5"/><rect x="3" y="5" width="18" height="14" rx="2"/></>,
  inbox: <><path d="M4 5h16l1.5 11.5A2 2 0 0 1 19.5 19h-15a2 2 0 0 1-2-2.5L4 5Z"/><path d="M3 14h5l1.5 2h5l1.5-2h5"/></>,
  mail: <><path d="M7 3h7l4 4v14H7z"/><path d="M14 3v5h5M10 13h5M10 17h5"/></>,
  approval: <><circle cx="12" cy="8" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0M18 11l1.5 1.5L22 10"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></>,
  memory: <><path d="m12 3 8 4.5v9L12 21l-8-4.5v-9z"/><path d="m8 10 4 2 4-2M8 14l4 2 4-2"/></>,
  trace: <><path d="M6 3v5M18 16v5M6 8c0 4 12 4 12 8"/><circle cx="6" cy="3" r="1.5"/><circle cx="18" cy="21" r="1.5"/></>,
  search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
  refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M18.5 9A7 7 0 0 0 6 6.5L4 9m16 6-2 2.5A7 7 0 0 1 5.5 15"/></>,
  sync: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M18 9a7 7 0 0 0-12-2L4 9m16 6-2 2a7 7 0 0 1-12-2"/></>,
  arrow: <path d="M5 12h14m-5-5 5 5-5 5"/>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  risk: <><path d="M12 3 2.8 20h18.4z"/><path d="M12 9v4m0 3h.01"/></>,
  tasks: <><rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 3h6v3H9zM9 11l1.5 1.5L14 9m-5 7h6"/></>,
  chevronLeft: <path d="m15 18-6-6 6-6"/>,
  chevronRight: <path d="m9 18 6-6-6-6"/>,
  sparkle: <><path d="m12 3 1.2 4.1L17 9l-3.8 1.9L12 15l-1.2-4.1L7 9l3.8-1.9z"/><path d="m19 15 .7 2.3L22 18.5l-2.3 1.2L19 22l-.7-2.3-2.3-1.2 2.3-1.2z"/></>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="M19 13.5v-3l-2-.7-.8-1.8.9-2-2.1-2.1-2 .9-1.8-.8-.7-2h-3l-.7 2-1.8.8-2-.9L.9 6l.9 2L1 9.8l-2 .7v3l2 .7.8 1.8-.9 2L3 20.1l2-.9 1.8.8.7 2h3l.7-2 1.8-.8 2 .9 2.1-2.1-.9-2 .8-1.8z" transform="translate(2) scale(.83)"/></>,
  check: <path d="m5 12 4 4L19 6"/>,
};

export default function Icon({ name, ...props }: { name: IconName } & SVGProps<SVGSVGElement>) {
  return <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name]}</svg>;
}
