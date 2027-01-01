import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { type ReactNode, useRef } from "react";

interface PanelProps {
  title: string;
  children: ReactNode;
  description?: ReactNode;
  side?: "left" | "right";
  onClose: () => void;
}

// The same focus and dismissal behaviour for navigation, task sheets and dialogs.
export function Panel({
  title,
  children,
  description,
  side,
  onClose,
}: PanelProps) {
  const opener = useRef(document.activeElement);
  const placement = side
    ? side === "right"
      ? "inset-y-0 right-0 w-full max-w-lg"
      : "inset-y-0 left-0 w-[min(320px,92vw)]"
    : "top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[min(680px,calc(100%-24px))] max-h-[92dvh] rounded-[14px]";
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-ink/35 z-40" />
        <Dialog.Content
          className={`fixed z-50 bg-white flex flex-col shadow-xl ${placement}`}
          {...(!description && { "aria-describedby": undefined })}
          onInteractOutside={(event) => {
            if (!side) event.preventDefault();
          }}
          onCloseAutoFocus={(event) => {
            if (opener.current instanceof HTMLElement) {
              event.preventDefault();
              opener.current.focus({ preventScroll: true });
            }
          }}
        >
          <div className="max-h-[40dvh] shrink-0 overflow-y-auto flex items-start justify-between gap-3 border-b border-line px-5 sm:px-6 py-4">
            <div className="py-1.5 min-w-0">
              <Dialog.Title className="text-xl">{title}</Dialog.Title>
              {description && (
                <Dialog.Description className="mt-1 text-muted">
                  {description}
                </Dialog.Description>
              )}
            </div>
            <Dialog.Close className="icon-button -mr-2" aria-label="Close">
              <X size={19} />
            </Dialog.Close>
          </div>
          <div
            className={`overflow-y-auto overscroll-contain grow ${side === "left" ? "p-4" : "p-5 sm:p-6 space-y-5"}`}
          >
            {children}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
