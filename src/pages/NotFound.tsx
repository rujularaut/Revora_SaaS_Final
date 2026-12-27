import { Link, useLocation } from "react-router-dom";
import { useEffect } from "react";
import { BackButton } from "@/components/navigation/BackButton";

const NotFound = () => {
  const location = useLocation();

  useEffect(() => {
    console.error("404 Error: User attempted to access non-existent route:", location.pathname);
  }, [location.pathname]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-muted px-6">
      <div className="text-center">
        <h1 className="mb-4 text-4xl font-bold">404</h1>
        <p className="mb-6 text-xl text-muted-foreground">Oops! Page not found</p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
          <BackButton />
          <Link to="/" className="text-primary underline hover:text-primary/90 text-xs font-medium">
            Return to Home
          </Link>
        </div>
      </div>
    </div>
  );
};

export default NotFound;
