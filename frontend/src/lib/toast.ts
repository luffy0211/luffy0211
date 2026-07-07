/**
 * Toast notification utility using Sonner.
 * Drop-in replacement for the old DOM-based toast.
 */
import { toast as sonnerToast } from "sonner";

export const toast = {
  success: (msg: string) => sonnerToast.success(msg),
  error: (msg: string) => sonnerToast.error(msg),
  info: (msg: string) => sonnerToast.info(msg),
  loading: (msg: string) => sonnerToast.loading(msg),
  promise: sonnerToast.promise,
};
