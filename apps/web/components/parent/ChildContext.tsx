import type { Child } from "@curious-relay/api-client";
export default function ChildContext({
  childrenProfiles,
  value,
  allChildren,
  onChange,
}: {
  childrenProfiles: Child[];
  value: string;
  allChildren: boolean;
  onChange: (id: string) => void;
}) {
  if (!childrenProfiles.length) return null;
  return (
    <div className="child-context">
      <label htmlFor="selected-child">Selected child</label>
      <select
        id="selected-child"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {allChildren && <option value="">All children</option>}
        {childrenProfiles.map((child) => (
          <option key={child.id} value={child.id}>
            {child.display_name}
          </option>
        ))}
      </select>
    </div>
  );
}
