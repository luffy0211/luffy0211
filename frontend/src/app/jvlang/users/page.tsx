"use client";

import { useState } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { useDeleteUser, useUsers } from "@/hooks/use-users";
import { useAuth } from "@/providers/auth-provider";
import { formatDateTime } from "@/lib/format";
import { toast } from "@/lib/toast";
import { Trash2 } from "lucide-react";

export default function UsersPage() {
  const { user: current } = useAuth();
  const { data, isLoading } = useUsers();
  const del = useDeleteUser();
  const [confirmId, setConfirmId] = useState<number | null>(null);

  const isAdmin = current?.role === "admin";

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">用户列表 ({data?.length ?? 0})</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-12">ID</TableHead>
              <TableHead>用户名</TableHead>
              <TableHead>邮箱</TableHead>
              <TableHead className="w-24">角色</TableHead>
              <TableHead className="w-44">注册时间</TableHead>
              {isAdmin && <TableHead className="w-20" />}
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={isAdmin ? 6 : 5}>
                  <Skeleton className="h-9" />
                </TableCell>
              </TableRow>
            ) : (
              (data ?? []).map((u) => (
                <TableRow key={u.id}>
                  <TableCell className="font-mono text-xs text-slate-500">
                    #{u.id}
                  </TableCell>
                  <TableCell className="text-sm font-medium text-slate-700">
                    {u.username}
                  </TableCell>
                  <TableCell className="text-xs text-slate-500">
                    {u.email || "—"}
                  </TableCell>
                  <TableCell>
                    <Badge tone={u.role === "admin" ? "brand" : "muted"}>
                      {u.role === "admin" ? "管理员" : "用户"}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-xs text-slate-500">
                    {formatDateTime(u.created_at)}
                  </TableCell>
                  {isAdmin && (
                    <TableCell>
                      {u.id !== current?.id && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setConfirmId(u.id)}
                          className="text-danger hover:text-danger hover:bg-danger-bg"
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))
            )}
            {!isLoading && (data?.length ?? 0) === 0 && (
              <TableRow>
                <TableCell colSpan={isAdmin ? 6 : 5} className="h-24 text-center text-xs text-muted-foreground">
                  暂无用户
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>

        <ConfirmDialog
          open={confirmId !== null}
          onOpenChange={(v) => !v && setConfirmId(null)}
          title="删除该用户？"
          description="此操作不可撤销。"
          destructive
          confirmText="确认删除"
          loading={del.isPending}
          onConfirm={async () => {
            if (!confirmId) return;
            try {
              await del.mutateAsync(confirmId);
              toast.success("已删除");
              setConfirmId(null);
            } catch (err) {
              toast.error(err instanceof Error ? err.message : "删除失败");
            }
          }}
        />
      </CardContent>
    </Card>
  );
}
