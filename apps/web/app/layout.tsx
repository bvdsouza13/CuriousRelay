import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Curious Relay · Practice. Explore. Make it yours.",
  description:
    "A private family space for guided reading practice, real-world interests, and everyday independence.",
};
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
