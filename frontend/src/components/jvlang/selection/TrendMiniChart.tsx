"use client";
import { Area, AreaChart, ResponsiveContainer, XAxis, YAxis, Tooltip } from "recharts";
export function TrendMiniChart({ data }: { data: { date: string; sales: number }[] }) {
  return (<div className="h-32"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data}><defs><linearGradient id="trendGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#4158d0" stopOpacity={0.4} /><stop offset="100%" stopColor="#4158d0" stopOpacity={0.02} /></linearGradient></defs><XAxis dataKey="date" tick={{ fontSize: 10, fill: "#9ca3af" }} tickFormatter={(s: string) => s.slice(5)} /><YAxis tick={{ fontSize: 10, fill: "#9ca3af" }} /><Tooltip contentStyle={{ fontSize: 11, borderRadius: 8 }} /><Area type="monotone" dataKey="sales" stroke="#4158d0" strokeWidth={2} fill="url(#trendGrad)" /></AreaChart></ResponsiveContainer></div>);
}
