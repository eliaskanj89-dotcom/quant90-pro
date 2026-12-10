import { useEffect, useRef } from "react";
import type { ECharts } from "echarts/core";
import { useTheme } from "../lib/session";

/** Cumulative units line. ECharts is loaded on demand so it never weighs down the first page. */
export default function EquityChart({ points, height = 260 }: { points: { t: string; units: number }[]; height?: number }) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<ECharts | null>(null);
  const { dark } = useTheme();
  useEffect(() => {
    let disposed = false;
    (async () => {
      const [{ init, use }, { LineChart }, { GridComponent, TooltipComponent }, { CanvasRenderer }] = await Promise.all([
        import("echarts/core"), import("echarts/charts"), import("echarts/components"), import("echarts/renderers"),
      ]);
      use([LineChart, GridComponent, TooltipComponent, CanvasRenderer]);
      if (disposed || !el.current) return;
      chart.current?.dispose();
      const c = (chart.current = init(el.current, undefined, { renderer: "canvas" }));
      const ink = dark ? "#98a2ae" : "#5b6470", line = dark ? "#333a42" : "#d9dde2", accent = dark ? "#5b92f5" : "#1f5fd6";
      c.setOption({
        animation: false, grid: { left: 44, right: 12, top: 12, bottom: 28 },
        tooltip: { trigger: "axis", valueFormatter: (v: number) => `${v >= 0 ? "+" : ""}${Number(v).toFixed(2)} units` },
        xAxis: { type: "time", axisLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
        yAxis: { type: "value", axisLabel: { color: ink, formatter: "{value}u" }, splitLine: { lineStyle: { color: line } } },
        series: [{ type: "line", data: points.map((p) => [p.t, p.units]), showSymbol: points.length < 40, symbolSize: 6, lineStyle: { width: 2, color: accent }, itemStyle: { color: accent },
          markLine: { silent: true, symbol: "none", lineStyle: { color: ink, type: "dashed" }, data: [{ yAxis: 0 }], label: { show: false } } }],
      });
    })();
    const onResize = () => chart.current?.resize();
    window.addEventListener("resize", onResize);
    return () => { disposed = true; window.removeEventListener("resize", onResize); chart.current?.dispose(); };
  }, [points, dark]);
  return <div ref={el} style={{ height }} role="img" aria-label={`Cumulative units chart with ${points.length} settled selections`} />;
}
