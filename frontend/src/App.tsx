import { useCallback, useEffect, useState } from "react";
import { Header, type RoutePath } from "./components/Header";
import { LandingPage } from "./pages/LandingPage";
import { ReviewPage } from "./pages/ReviewPage";

function getInitialRoute(): RoutePath {
  return window.location.pathname.startsWith("/review") ? "/review" : "/";
}

export function App() {
  const [route, setRoute] = useState<RoutePath>(getInitialRoute);
  const [hasResults, setHasResults] = useState<boolean>(false);
  const [resetSignal, setResetSignal] = useState<number>(0);

  useEffect(() => {
    const onPopState = () => {
      setRoute(getInitialRoute());
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    document.title =
      route === "/review"
        ? "Review a pull request — pr-intelligence"
        : "PR Intelligence — Multi-Agent Code Review";
  }, [route]);

  const handleNavigate = useCallback((path: RoutePath, sectionId?: string) => {
    const targetUrl = sectionId ? `${path}#${sectionId}` : path;
    if (window.location.pathname + window.location.hash !== targetUrl) {
      window.history.pushState({}, "", targetUrl);
    }

    setRoute(path);

    if (sectionId) {
      window.requestAnimationFrame(() => {
        window.setTimeout(() => {
          const el = document.getElementById(sectionId);
          if (el) {
            el.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        }, 40);
      });
    } else {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, []);

  const handleResetReview = useCallback(() => {
    setResetSignal((count) => count + 1);
  }, []);

  return (
    <div className="min-h-screen bg-[#0f0f0f] text-[#f2f3f5]">
      <Header
        hasResults={hasResults}
        onNavigate={handleNavigate}
        onResetReview={handleResetReview}
        route={route}
      />
      {route === "/" ? (
        <LandingPage onNavigate={handleNavigate} />
      ) : (
        <ReviewPage
          onResultsChange={setHasResults}
          resetSignal={resetSignal}
        />
      )}
    </div>
  );
}

export default App;
