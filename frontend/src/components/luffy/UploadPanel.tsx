"use client";

import Products from "./Products";
import PlatformLoginBar from "./PlatformLoginBar";

export default function UploadPanel() {
  return (
    <div className="space-y-4">
      <PlatformLoginBar codes={["weixin", "shipinhao", "xhs", "doudian", "qianniu"]} />
      <Products />
    </div>
  );
}
