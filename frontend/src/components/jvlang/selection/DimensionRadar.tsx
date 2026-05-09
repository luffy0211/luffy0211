"use client";
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer } from "recharts";
const DIM_LABELS = [{ key: "trend_momentum", label: "趋势" },{ key: "blue_ocean", label: "蓝海" },{ key: "season_fit", label: "季节" },{ key: "profit_potential", label: "利润" },{ key: "compliance_safety", label: "合规" },{ key: "audience_match", label: "受众" },{ key: "return_risk", label: "退货" },{ key: "supply_stability", label: "货源" }];
export function DimensionRadar({ dimensions }: { dimensions: any }) {
  const data = DIM_LABELS.map(d => ({ label: d.label, score: dimensions[d.key]?.score ?? 0 }));
  return (<div className="h-64"><ResponsiveContainer width="100%" height="100%"><RadarChart data={data} cx="50%" cy="50%" outerRadius="80%"><PolarGrid stroke="#e0e7ff" /><PolarAngleAxis dataKey="label" tick={{ fontSize: 11, fill: "#4158d0" }} /><PolarRadiusAxis angle={90} domain={[0, 100]} tick={{ fontSize: 9, fill: "#9ca3af" }} /><Radar name="评分" dataKey="score" stroke="#4158d0" fill="#4158d0" fillOpacity={0.35} /></RadarChart></ResponsiveContainer></div>);
}
