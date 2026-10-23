import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Academia Exam Studio | Hệ thống sinh đề thi",
  description: "Tạo và soát xét đề thi từ học liệu giảng viên bằng RAG và Gemini.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="vi"><body>{children}</body></html>;
}
