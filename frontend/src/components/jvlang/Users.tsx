"use client";

import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { getUsers, deleteUser, type UserInfo } from "@/lib/jvlang-api";

export default function Users() {
  const [users, setUsers] = useState<UserInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState<number | null>(null);

  const fetchUsers = async () => {
    try {
      const { data } = await getUsers();
      setUsers(data);
    } catch {
      setError("加载用户列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let mounted = true;
    fetchUsers().finally(() => { if (!mounted) return; });
    return () => { mounted = false; };
  }, []);

  const handleDelete = async (id: number, username: string) => {
    if (!window.confirm(`确定要删除用户 "${username}" 吗？`)) return;
    setDeleting(id);
    try {
      await deleteUser(id);
      setUsers((prev) => prev.filter((u) => u.id !== id));
    } catch (err: unknown) {
      alert((err as Error).message || "删除失败");
    } finally {
      setDeleting(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-bold text-neutral-800">用户管理</h2>
        <span className="text-sm text-neutral-500">共 {users.length} 个用户</span>
      </div>

      {error && (
        <div className="text-sm text-red-500 bg-red-50 border border-red-200 rounded-lg px-4 py-3">{error}</div>
      )}

      <div className="dd-table">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="px-4 py-2.5 text-left">ID</th>
              <th className="px-4 py-2.5 text-left">用户名</th>
              <th className="px-4 py-2.5 text-left">角色</th>
              <th className="px-4 py-2.5 text-left">注册时间</th>
              <th className="px-4 py-2.5 text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {users.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-12 text-center text-neutral-400">暂无用户</td>
              </tr>
            ) : (
              users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-2.5 text-neutral-500">{u.id}</td>
                  <td className="px-4 py-2.5 font-medium text-neutral-800">{u.username}</td>
                  <td className="px-4 py-2.5">
                    <span className={`dd-badge text-[11px] ${
                      u.role === "admin" ? "dd-badge-gradient" : "dd-badge-info"
                    }`}>
                      {u.role === "admin" ? "管理员" : "用户"}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-neutral-500">
                    {new Date(u.created_at).toLocaleDateString("zh-CN")}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <button
                      onClick={() => handleDelete(u.id, u.username)}
                      disabled={deleting === u.id}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-medium text-red-500 hover:bg-red-50 disabled:opacity-50 transition"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      {deleting === u.id ? "删除中..." : "删除"}
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
