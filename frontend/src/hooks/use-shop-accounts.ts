import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { listShopAccounts, createShopAccount, deleteShopAccount, loginShopAccount, logoutShopAccount } from "@/lib/api/shop-accounts";

export function useShopAccounts(platformCode?: string) {
  return useQuery({
    queryKey: ["shop-accounts", platformCode || "all"],
    queryFn: () => listShopAccounts(platformCode),
    refetchInterval: 30_000,
  });
}

export function useCreateShopAccount() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ code, name }: { code: string; name: string }) =>
      createShopAccount(code, name),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["shop-accounts"] }),
  });
}

export function useDeleteShopAccount() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteShopAccount(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["shop-accounts"] }),
  });
}

export function useLoginShopAccount() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, capability }: { id: number; capability?: string }) =>
      loginShopAccount(id, capability),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["shop-accounts"] }),
  });
}

export function useLogoutShopAccount() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => logoutShopAccount(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["shop-accounts"] }),
  });
}
