import type { ReactNode } from "react";

export default function Badge({ children, tone = "neutral", title }: { children: ReactNode; tone?: string; title?: string }) {
  return <span className={"badge badge-" + tone} title={title}>{children}</span>;
}
