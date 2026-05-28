"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function JvlangIndexPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/jvlang/dashboard");
  }, [router]);
  return null;
}
