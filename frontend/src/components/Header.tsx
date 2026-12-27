export type RoutePath = "/" | "/review";

interface HeaderProps {
  route: RoutePath;
  hasResults?: boolean;
  onNavigate: (path: RoutePath, sectionId?: string) => void;
  onResetReview?: () => void;
}

const NAV_ITEMS = [
  { id: "product", label: "product" },
  { id: "protocol", label: "protocol" },
  { id: "safety", label: "safety" },
  { id: "faq", label: "faq" },
] as const;

export function Header({
  route,
  hasResults = false,
  onNavigate,
  onResetReview,
}: HeaderProps) {
  return (
    <header className="fixed top-0 left-0 z-50 h-16 w-full border-b border-hairline bg-[#0f0f0f]">
      <div className="mx-auto flex h-full max-w-7xl items-center justify-between px-6 lg:px-20">
        <a
          className="font-label flex items-center gap-1.5 text-base font-medium tracking-tight text-[#f2f3f5] transition-opacity duration-150 hover:opacity-90"
          href="/"
          onClick={(e) => {
            e.preventDefault();
            onNavigate("/");
          }}
        >
          <span>&gt; pr-intelligence</span>
          <span
            aria-hidden="true"
            className="cursor-blink inline-block h-4 w-2 bg-[#dafa9c]"
          />
        </a>

        <nav aria-label="Primary" className="hidden items-center gap-8 md:flex">
          {NAV_ITEMS.map((item) => {
            const isActive = route === "/" && item.id === "product";
            return (
              <a
                key={item.id}
                className={`font-label text-sm transition-colors duration-150 ${
                  isActive
                    ? "border-b-2 border-[#dafa9c] pb-1 text-[#dafa9c] hover:text-[#f2f3f5]"
                    : "pb-1 text-[#90949c] hover:text-[#f2f3f5]"
                }`}
                href={`/#${item.id}`}
                onClick={(e) => {
                  e.preventDefault();
                  onNavigate("/", item.id);
                }}
              >
                {item.label}
              </a>
            );
          })}
        </nav>

        {route === "/" ? (
          <button
            className="font-label cursor-pointer rounded-[4px] bg-[#dafa9c] px-4 py-2 text-xs font-medium text-[#0f0f0f] transition-all duration-150 hover:bg-[#c8ec84] active:scale-95"
            onClick={() => onNavigate("/review")}
            type="button"
          >
            Review a PR
          </button>
        ) : hasResults && onResetReview ? (
          <button
            className="font-label cursor-pointer rounded-[4px] bg-[#dafa9c] px-4 py-2 text-xs font-medium text-[#0f0f0f] transition-all duration-150 hover:bg-[#c8ec84] active:scale-95"
            onClick={onResetReview}
            type="button"
          >
            New review
          </button>
        ) : (
          <button
            className="font-label cursor-pointer rounded-[8px] border border-hairline bg-[#17181a] px-3.5 py-2 text-xs text-[#f2f3f5] transition-colors duration-150 hover:bg-[#1f2023] active:scale-95"
            onClick={() => onNavigate("/")}
            type="button"
          >
            Back to overview
          </button>
        )}
      </div>
    </header>
  );
}
