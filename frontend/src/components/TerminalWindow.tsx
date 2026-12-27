import type { ReactNode } from "react";
import { TerminalDots } from "./TerminalDots";

interface TerminalWindowProps {
  title: ReactNode;
  rightSlot?: ReactNode;
  children: ReactNode;
  className?: string;
  headerBgClass?: string;
  roundedClass?: string;
  ariaLabel?: string;
}

export function TerminalWindow({
  title,
  rightSlot,
  children,
  className = "",
  headerBgClass = "bg-[#1f2023]",
  roundedClass = "rounded-[6px]",
  ariaLabel,
}: TerminalWindowProps) {
  return (
    <div
      aria-label={ariaLabel}
      className={`overflow-hidden border border-hairline bg-[#17181a] ${roundedClass} ${className}`}
    >
      <div
        className={`flex min-h-10 flex-wrap items-center justify-between gap-3 border-b border-hairline px-4 py-2 ${headerBgClass}`}
      >
        <div className="flex min-w-0 items-center gap-3">
          <TerminalDots className="shrink-0" />
          <div className="font-label truncate text-xs text-[#90949c]">{title}</div>
        </div>
        {rightSlot ? <div className="flex shrink-0 items-center gap-2.5">{rightSlot}</div> : null}
      </div>
      {children}
    </div>
  );
}
