import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Dodge Index", template: "%s · Dodge Index" },
  description:
    "How often do Indian ministers leave Lok Sabha questions unanswered? Every written answer from 2015 to 2026, scored by a language model.",
};

const NAV = [
  { href: "/ministries/", label: "Ministries" },
  { href: "/mps/", label: "MPs" },
  { href: "/explore/", label: "Answers" },
  { href: "/method/", label: "Method" },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen">
        <header className="border-b border-line">
          <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-4">
            <Link href="/" className="flex items-baseline gap-2 font-semibold tracking-tight">
              <span className="inline-block h-2.5 w-2.5 translate-y-[-1px] rounded-full bg-main" aria-hidden />
              Dodge Index
            </Link>
            <nav className="flex gap-5 text-sm text-ink-2">
              {NAV.map((n) => (
                <Link key={n.href} href={n.href} className="hover:text-ink">
                  {n.label}
                </Link>
              ))}
            </nav>
          </div>
        </header>
        <main className="mx-auto max-w-5xl px-4 pb-24">{children}</main>
        <footer className="border-t border-line">
          <div className="mx-auto max-w-5xl px-4 py-8 text-sm leading-relaxed text-ink-3">
            <p>
              Questions and answers from{" "}
              <a className="link" href="https://huggingface.co/datasets/opensansad/lok-sabha-qa">
                OpenSansad
              </a>{" "}
              (CC BY 4.0). MP parties from Wikipedia member lists (CC BY-SA 4.0). Scores are model estimates, not
              verdicts: read the answer before you quote it.{" "}
              <a className="link" href="https://github.com/dhruv9097/dodge-index">
                Code and data on GitHub
              </a>
              .
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
