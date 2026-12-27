export function TerminalDots({ className = "" }: { className?: string }) {
  return (
    <div aria-hidden="true" className={`flex items-center gap-[7px] ${className}`}>
      <span className="h-[10px] w-[10px] rounded-full bg-[#ff5f57]" />
      <span className="h-[10px] w-[10px] rounded-full bg-[#febc2e]" />
      <span className="h-[10px] w-[10px] rounded-full bg-[#28c840]" />
    </div>
  );
}
