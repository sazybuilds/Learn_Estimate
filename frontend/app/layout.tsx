import "./globals.css";
export const metadata = {
  title: "Learn / Estimate — Classroom Comprehension",
  description: "Help teachers see what students understand after a lesson.",
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
