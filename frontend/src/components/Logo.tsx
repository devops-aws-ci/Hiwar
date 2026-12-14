import { MessagesSquare } from "lucide-react";
import { cn } from "@/lib/utils";

/** Hiwar brand mark. */
export function Logo({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-primary-foreground",
        className,
      )}
    >
      <MessagesSquare className="h-6 w-6" />
    </div>
  );
}
