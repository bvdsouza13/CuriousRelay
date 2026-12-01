"use client";
import { usePathname } from "next/navigation";
import { House, Users, CalendarDays, LibraryBig, Settings } from "lucide-react";
import type { Session } from "@curious-relay/api-client";
import {
  currentParentRoute,
  parentPath,
  parentSections,
  toolAllowed,
  type ParentSection,
} from "@/lib/navigation";
const symbols = {
  overview: House,
  children: Users,
  plan: CalendarDays,
  library: LibraryBig,
  settings: Settings,
};
export default function ParentShell({ session }: { session: Session }) {
  const pathname = usePathname();
  const { section, childId } = currentParentRoute(
    pathname,
    window.location.search,
  );
  const child =
    session.children.find((item) => item.id === childId) || session.children[0];
  return (Object.keys(parentSections) as ParentSection[])
    .filter((key) =>
      parentSections[key].tools.some((tool) => toolAllowed(session, tool)),
    )
    .map((key) => {
      const Icon = symbols[key];
      return (
        <a
          key={key}
          className={`nav-item ${section === key ? "active" : ""}`}
          aria-current={section === key ? "page" : undefined}
          href={parentPath(key, child?.id)}
        >
          <Icon size={20} />
          {parentSections[key].label}
        </a>
      );
    });
}
