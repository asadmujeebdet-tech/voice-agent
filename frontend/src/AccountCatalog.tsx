import { useEffect, useState } from "react";
import { api, type Resource } from "./api";

type Catalog = {
  aliases: Record<string, Record<string, string>>;
  groups: Record<string, string[]>;
};

export function AccountCatalog({ resources, onSaved }: { resources: Resource[]; onSaved: () => void }) {
  const [catalog, setCatalog] = useState<Catalog>({ aliases: {}, groups: {} });
  const [selectedGroup, setSelectedGroup] = useState("");
  const [newGroup, setNewGroup] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let alive = true;
    api<Catalog>("catalog")
      .then((value) => { if (alive) setCatalog(value); })
      .catch((error) => { if (alive) setMessage((error as Error).message); });
    return () => { alive = false; };
  }, []);

  const updateAlias = (key: string, language: string, value: string) => {
    setCatalog((current) => ({
      ...current,
      aliases: {
        ...current.aliases,
        [key]: { ...(current.aliases[key] || {}), [language]: value },
      },
    }));
  };

  const createGroup = () => {
    const name = newGroup.trim();
    if (!name || catalog.groups[name]) return;
    setCatalog((current) => ({
      ...current,
      groups: { ...current.groups, [name]: [] },
    }));
    setSelectedGroup(name);
    setNewGroup("");
  };

  const toggleMember = (key: string, checked: boolean) => {
    if (!selectedGroup) return;
    setCatalog((current) => {
      const members = new Set(current.groups[selectedGroup] || []);
      if (checked) members.add(key);
      else members.delete(key);
      return {
        ...current,
        groups: { ...current.groups, [selectedGroup]: [...members] },
      };
    });
  };

  const save = async () => {
    setBusy(true);
    setMessage("");
    try {
      const saved = await api<Catalog>("catalog", catalog);
      setCatalog(saved);
      setMessage("Aliases and account groups saved locally.");
      onSaved();
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel space-y-4">
      <div>
        <h3>Account aliases and groups</h3>
        <p>Use familiar names in English, Urdu or Punjabi, and group accounts for portfolio questions.</p>
      </div>
      {resources.map((resource) => (
        <div className="space-y-2 border-b border-slate-700/60 pb-3" key={resource.key}>
          <b>{resource.source.toUpperCase()} · {resource.name}</b>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            {(["en", "ur", "ur-Latn", "pa", "pa-Shahmukhi", "hi", "ar"] as const).map((language) => (
              <label className="space-y-1" key={language}>
                <small>{({
                  en: "English alias",
                  ur: "Urdu-script alias",
                  "ur-Latn": "Roman Urdu alias",
                  pa: "Punjabi · Gurmukhi alias",
                  "pa-Shahmukhi": "Punjabi · Shahmukhi alias",
                  hi: "Hindi alias",
                  ar: "Arabic alias",
                } as Record<string, string>)[language]}</small>
                <input
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"
                  maxLength={80}
                  value={catalog.aliases[resource.key]?.[language] || ""}
                  onChange={(event) => updateAlias(resource.key, language, event.target.value)}
                  placeholder={resource.name}
                />
              </label>
            ))}
          </div>
        </div>
      ))}
      <div className="space-y-3">
        <b>Account groups</b>
        <div className="flex flex-wrap gap-2">
          <input
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"
            value={newGroup}
            maxLength={60}
            onChange={(event) => setNewGroup(event.target.value)}
            placeholder="New group, e.g. Gaming apps"
          />
          <button className="ghost" type="button" onClick={createGroup}>Add group</button>
        </div>
        <select
          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"
          value={selectedGroup}
          onChange={(event) => setSelectedGroup(event.target.value)}
        >
          <option value="">Select a group to edit</option>
          {Object.keys(catalog.groups).map((name) => <option key={name} value={name}>{name}</option>)}
        </select>
        {selectedGroup && (
          <>
            {resources.map((resource) => (
              <label className="flex items-center gap-3" key={resource.key}>
                <input
                  type="checkbox"
                  checked={(catalog.groups[selectedGroup] || []).includes(resource.key)}
                  onChange={(event) => toggleMember(resource.key, event.target.checked)}
                />
                <span>{resource.source.toUpperCase()} · {resource.name} · {resource.currency}</span>
              </label>
            ))}
            <button className="ghost" type="button" onClick={() => {
              setCatalog((current) => {
                const groups = { ...current.groups };
                delete groups[selectedGroup];
                return { ...current, groups };
              });
              setSelectedGroup("");
            }}>Delete selected group</button>
          </>
        )}
      </div>
      <div className="between">
        <small role="status">{message}</small>
        <button className="primary" type="button" disabled={busy || !resources.length} onClick={() => void save()}>
          {busy ? "Saving…" : "Save aliases and groups"}
        </button>
      </div>
    </section>
  );
}
