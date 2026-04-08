"use client";

import Image from "next/image";
import { useAppStore } from "@/lib/store";
import { Check, User } from "lucide-react";

export function ModelLibrary() {
  const models = useAppStore((s) => s.models);
  const selectedModelId = useAppStore((s) => s.selectedModelId);
  const selectModel = useAppStore((s) => s.selectModel);

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <User className="w-4 h-4 text-indigo-500" />
        <h3 className="text-sm font-semibold text-slate-700">模特选择</h3>
      </div>

      <div className="grid grid-cols-2 gap-2">
        {models.map((model) => {
          const isSelected = selectedModelId === model.id;
          return (
            <div
              key={model.id}
              className={`relative rounded-xl overflow-hidden cursor-pointer border-2 transition-all duration-200 hover:scale-[1.03] ${
                isSelected
                  ? "border-indigo-500 ring-2 ring-indigo-200 shadow-md"
                  : "border-slate-200 hover:border-indigo-300"
              }`}
              onClick={() => selectModel(model.id)}
            >
              <div className="aspect-[3/4] relative bg-slate-100">
                <Image
                  src={model.url}
                  alt={model.label}
                  fill
                  className="object-cover"
                  unoptimized
                />
                {isSelected && (
                  <div className="absolute inset-0 bg-indigo-500/15" />
                )}
              </div>
              <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/70 to-transparent p-2">
                <p className="text-xs text-white text-center font-medium">
                  {model.label}
                </p>
              </div>
              {isSelected && (
                <div className="absolute top-1.5 right-1.5 bg-indigo-500 text-white w-5 h-5 flex items-center justify-center rounded-full shadow-sm">
                  <Check className="w-3 h-3" />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
