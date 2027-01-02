import { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  ChartNoAxesCombined,
  LayoutGrid,
  Megaphone,
  UsersRound,
  History,
  Settings2,
  ShieldCheck,
  Languages,
  Mic,
  ArrowUp,
  ArrowUpRight,
  Volume2,
  VolumeX,
  CircleStop,
  RefreshCw,
  Plus,
  Trash2,
  Layers,
  Menu,
  X,
  LoaderCircle,
  ChevronRight,
  Activity,
  Coins,
  BarChart3,
  MessageSquarePlus,
} from "lucide-react";
import {
  init,
  api,
  source,
  type Accounts,
  type Resource,
  type Report,
  type Status,
} from "./api";
import { NeuralCore } from "./NeuralCore";
import { AccountCatalog } from "./AccountCatalog";
import { Result, Filters } from "./Reports";
import { openInput } from "./microphones";
import { capture } from "./audio";
import { startStreaming, type VoiceEvent } from "./streaming";
import "./style.css";
const nav = [
  ["Voice Assistant", AudioLines],
  ["Analytics Overview", ChartNoAxesCombined],
  ["Portfolio", BarChart3],
  ["Apps", LayoutGrid],
  ["Campaigns", Megaphone],
  ["Mediation", Coins],
  ["Diagnostics", Activity],
  ["Google Accounts", UsersRound],
  ["Session History", History],
  ["Settings", Settings2],
] as const;
const langs: Record<string, string> = {
  "": "Auto detect",
  en: "English",
  ur: "اردو",
  pa: "ਪੰਜਾਬੀ",
  hi: "हिन्दी",
  ar: "العربية",
  de: "Deutsch",
  es: "Español",
  fr: "Français",
};
const empty: Accounts = { resources: [], identities: [], notice: "" };
type Entry = { q: string; r: Report };
type ChatTurn = { id: string; question: string; report?: Report; failure?: string };
function App() {
  const [page, setPage] = useState<string>(nav[0][0]),
    [menu, setMenu] = useState(false);
  const [accounts, setAccounts] = useState<Accounts>(empty),
    [status, setStatus] = useState<Status>();
  const [busy, setBusy] = useState(""),
    [error, setError] = useState(""),
    [scope, setScope] = useState("");
  const [lang, setLang] = useState(""),
    [auto, setAuto] = useState(true),
    [speaking, setSpeaking] = useState(false),
    [clarification, setClarification] = useState<{
      question: string;
      slot?: string;
      choices: { label: string; value: string }[];
    }>();
  const [draft, setDraft] = useState(""),
    [recording, setRecording] = useState(false),
    [history, setHistory] = useState<Entry[]>([]),
    [active, setActive] = useState<Entry>();
  const [mode, setMode] = useState<"voice" | "dictate">("voice");
  const [micId, selectMic] = useState("");
  const [inputs, setInputs] = useState<MediaDeviceInfo[]>([]);
  const [signal, setSignal] = useState(0);
  const [quiet, setQuiet] = useState(false);
  useEffect(() => {
    if (!recording) {
      setSignal(0);
      setQuiet(false);
      return;
    }
    let silentSince = Date.now();
    const meter = window.setInterval(() => {
      setSignal(level.current);
      if (level.current > 0.014) silentSince = Date.now();
      setQuiet(Date.now() - silentSince > 6500);
    }, 150);
    return () => window.clearInterval(meter);
  }, [recording]);
  const [lastQuestion, setLastQuestion] = useState("");
  const [conversation, setConversation] = useState<ChatTurn[]>([]);
  const voiceMessages = useRef<Map<number, string>>(new Map());
  const [portfolioPeriod, setPortfolioPeriod] = useState("last7");
  async function microphones() {
    if (navigator.mediaDevices?.enumerateDevices) {
      const devices = await navigator.mediaDevices.enumerateDevices();
      setInputs(
        devices.filter(
          (d) =>
            d.kind === "audioinput" && d.deviceId && d.deviceId !== "default",
        ),
      );
    }
  }
  useEffect(() => {
    const update = () => void microphones().catch(() => {});
    update();
    navigator.mediaDevices?.addEventListener("devicechange", update);
    return () =>
      navigator.mediaDevices?.removeEventListener("devicechange", update);
  }, []);
  const [session, newSession] = useState(crypto.randomUUID());
  const input = useRef<HTMLInputElement>(null),
    stop = useRef<(cancel?: boolean) => void>(undefined),
    level = useRef(0),
    audio = useRef<HTMLAudioElement>(null),
    playSeq = useRef(0),
    audioQueue = useRef<{ blob: Blob; turnId: number }[]>([]),
    queuePlaying = useRef(false),
    latestTurn = useRef(0),
    audioEndedTurn = useRef<number | undefined>(undefined),
    voiceStop = useRef<
      | { stop: () => void; interrupt: () => void; playbackDone: () => void }
      | undefined
    >(undefined);
  const selected = accounts.resources.find((x) => x.key === scope);
  const email = (r: Resource) =>
    accounts.identities.find((x) => x.owner === r.owner)?.name;
  const assistant = page === nav[0][0],
    analytics = [
      "Analytics Overview",
      "Apps",
      "Campaigns",
      "Mediation",
    ].includes(page);
  function halt() {
    playSeq.current++;
    audioQueue.current = [];
    queuePlaying.current = false;
    if (audio.current) {
      audio.current.pause();
      URL.revokeObjectURL(audio.current.src);
      audio.current.removeAttribute("src");
      audio.current = null;
    }
    setSpeaking(false);
  }
  async function task(
    state: string,
    fn: () => Promise<void>,
    onError?: (error: Error) => void,
  ) {
    setError("");
    setBusy(state);
    try {
      await fn();
    } catch (e) {
      const error = e as Error;
      setError(error.message);
      onError?.(error);
    } finally {
      setBusy("");
    }
  }
  function go(target: string, item?: Entry) {
    if (busy) return;
    halt();
    stop.current?.(true);
    stop.current = undefined;
    voiceStop.current?.stop();
    voiceStop.current = undefined;
    setRecording(false);
    setError("");
    setActive(item);
    setDraft("");
    setClarification(undefined);
    newSession(crypto.randomUUID());
    setPage(target);
    setMenu(false);
    window.scrollTo(0, 0);
  }
  async function load(refresh = true) {
    setStatus(await api<Status>("status"));
    const updated = refresh
      ? await api<Accounts>("refresh", {})
      : await api<Accounts>("accounts");
    setAccounts(updated);
    if (
      scope !== "__all__" &&
      !(
        scope.startsWith("group:") && updated.catalog?.groups?.[scope.slice(6)]
      ) &&
      !updated.resources.some((x) => x.key === scope)
    )
      setScope("");
  }
  useEffect(() => {
    void task("Checking local services", async () => {
      await init();
      await load(false);
      void api<Accounts>("refresh", {})
        .then(setAccounts)
        .catch((e) => setError(e.message));
    });
    const close = () => {
      stop.current?.(true);
      voiceStop.current?.stop();
      voiceStop.current = undefined;
      halt();
    };
    window.addEventListener("pagehide", close);
    return () => window.removeEventListener("pagehide", close);
  }, []);
  useEffect(() => {
    if (page !== "Google Accounts") return;
    let alive = true;
    const focus = () => {
      api<Accounts>("accounts")
        .then((data) => {
          if (alive) setAccounts(data);
        })
        .catch((e) => setError(e.message));
    };
    focus();
    const timer = window.setInterval(focus, 2500);
    window.addEventListener("focus", focus);
    return () => {
      alive = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", focus);
    };
  }, [page]);
  async function speak(r: Report) {
    halt();
    if (!status?.voices.includes(r.spokenLanguage)) {
      setError("No matching Piper voice installed. Showing the text answer.");
      return;
    }
    const seq = playSeq.current;
    setSpeaking(true);
    try {
      const data = await api<Blob>("speak", {
        text: [r.source, r.range, r.answer]
          .filter(Boolean)
          .join(". ")
          .slice(0, 800),
        language: r.spokenLanguage,
      });
      if (seq !== playSeq.current) return;
      const player = new Audio(URL.createObjectURL(data));
      audio.current = player;
      player.onended = halt;
      await player.play();
    } catch (e) {
      if (seq === playSeq.current) {
        halt();
        setError((e as Error).message);
      }
    }
  }
  function ask(question: string, plan?: object, selectedScope = scope) {
    if (busy || (!question.trim() && !plan)) return;
    halt();
    if (voiceStop.current) {
      voiceStop.current.stop();
      voiceStop.current = undefined;
      setRecording(false);
    }
    setActive(undefined);
    const asked = clarification ? lastQuestion : question;
    if (!clarification) setLastQuestion(question);
    const turnId = crypto.randomUUID();
    if (assistant && !plan) {
      setConversation((turns) => [
        ...turns,
        { id: turnId, question: asked || question },
      ]);
    }
    setClarification(undefined);
    void task(
      plan
        ? "Fetching report"
        : "Interpreting your question and checking Google",
      async () => {
        const r = await api<
          Report & {
            type?: string;
            question?: string;
            slot?: string;
            resume_question?: string;
            choices?: { label: string; value: string }[];
          }
        >("report", {
          scope: selectedScope,
          session,
          language: lang,
          ...(plan
            ? { plan: { ...plan, language: lang || "en" } }
            : { question }),
        });
        if (r.type === "clarification") {
          setClarification({
            question: r.question || "Please clarify.",
            slot: r.slot,
            choices: r.choices || [],
          });
          setDraft("");
          setLastQuestion(r.resume_question || asked);
          if (assistant && !plan) {
            setConversation((turns) =>
              turns.filter((turn) => turn.id !== turnId),
            );
          }
          setBusy("");
          return;
        }
        setClarification(undefined);

        const entry = { q: asked || page + " · " + r.range, r };
        setActive(entry);
        if (assistant && !plan) {
          setConversation((turns) =>
            turns.map((turn) =>
              turn.id === turnId ? { ...turn, report: r } : turn,
            ),
          );
        }
        setHistory((h) => [entry, ...h].slice(0, 30));
        if (!plan) {
          setDraft(
            r.type === "message" && r.source === "Voice Agent" ? asked : "",
          );
          if (auto && status?.voices.includes(r.spokenLanguage)) void speak(r);
        }
      },
      (error) => {
        if (assistant && !plan) {
          setConversation((turns) =>
            turns.map((turn) =>
              turn.id === turnId ? { ...turn, failure: error.message } : turn,
            ),
          );
        }
      },
    );
  }
  async function toggle() {
    if (stop.current) {
      stop.current();
      stop.current = undefined;
      return;
    }
    if (voiceStop.current && speaking) {
      voiceStop.current.interrupt();
      halt();
      setBusy("");
      setRecording(true);
      return;
    }
    if (voiceStop.current) {
      voiceStop.current.stop();
      halt();
      voiceStop.current = undefined;
      setRecording(false);
      setBusy("");
      return;
    }
    if (!status?.stt) {
      setError(
        "Run Models.cmd to enable local Whisper. Typed questions remain available.",
      );
      return;
    }
    halt();
    if (mode === "dictate") {
      await task("Opening microphone", async () => {
        stop.current = await capture(
          (blob) => {
            stop.current = undefined;
            setRecording(false);
            void task("Transcribing locally", async () => {
              const r = await api<{ text: string }>(
                "listen?language=" + lang,
                blob,
              );
              setDraft(r.text);
              window.setTimeout(() => input.current?.focus(), 50);
            });
          },
          level,
          micId,
        );
        setRecording(true);
      });
      return;
    }
    latestTurn.current = 0;
    setDraft("");
    await task("Connecting voice stream", async () => {
      const stream = await startStreaming(
        (event: VoiceEvent) => {
          if (event.turn_id < latestTurn.current) return;
          if (event.turn_id > latestTurn.current) {
            latestTurn.current = event.turn_id;
            audioEndedTurn.current = undefined;
            halt();
          }
          if (event.type === "state") {
            setBusy(
              ["idle", "listening", "asking", "speaking"].includes(event.state)
                ? ""
                : event.state,
            );
            if (event.state === "listening") setRecording(true);
            if (event.state === "idle" || event.state === "speaking")
              setRecording(true);
          } else if (event.type === "partial_transcript") {
            setDraft(event.text);
          } else if (event.type === "final_transcript") {
            setDraft(event.text);
            setLastQuestion(event.text);
            setError("");
            const id = "voice-" + event.turn_id;
            voiceMessages.current.set(event.turn_id, id);
            setConversation((turns) => [
              ...turns,
              { id, question: event.text },
            ]);
          } else if (event.type === "clarification") {
            setClarification({
              question: event.question,
              slot: event.slot,
              choices: event.choices || [],
            });
            setDraft("");
            setActive(undefined);
            setRecording(true);
            setBusy("");
          } else if (event.type === "audio_start") {
            audioQueue.current = [];
            queuePlaying.current = false;
            setSpeaking(true);
          } else if (event.type === "audio_end") {
            audioEndedTurn.current = event.turn_id;
            if (!queuePlaying.current && !audioQueue.current.length) {
              setSpeaking(false);
              voiceStop.current?.playbackDone();
            }
          } else if (event.type === "report") {
            const r = event.report as Report;
            const entry = { q: event.question, r };
            setDraft("");
            setActive(entry);
            const id = voiceMessages.current.get(event.turn_id);
            voiceMessages.current.delete(event.turn_id);
            setConversation((turns) => {
              const found = id && turns.some((turn) => turn.id === id);
              return found
                ? turns.map((turn) => turn.id === id ? { ...turn, report: r } : turn)
                : [...turns, { id: crypto.randomUUID(), question: event.question, report: r }];
            });
            setHistory((h) => [entry, ...h].slice(0, 30));
            setClarification(undefined);
          } else if (event.type === "audio_warning") {
            setError(event.message);
          } else if (event.type === "error") {
            const id = voiceMessages.current.get(event.turn_id);
            voiceMessages.current.delete(event.turn_id);
            if (id) {
              setConversation((turns) =>
                turns.map((turn) =>
                  turn.id === id ? { ...turn, failure: event.message } : turn,
                ),
              );
            }
            audioQueue.current = [];
            queuePlaying.current = false;
            setSpeaking(false);
            setError(event.message);
            voiceStop.current?.stop();
            voiceStop.current = undefined;
            setRecording(false);
            halt();
            setBusy("");
          }
        },
        (blob, turnId) => {
          if (turnId !== latestTurn.current) return;
          audioQueue.current.push({ blob, turnId });
          if (queuePlaying.current) return;
          const playNext = () => {
            let next = audioQueue.current.shift();
            while (next && next.turnId !== latestTurn.current)
              next = audioQueue.current.shift();
            if (!next) {
              queuePlaying.current = false;
              audio.current = null;
              setSpeaking(false);
              if (audioEndedTurn.current === latestTurn.current)
                voiceStop.current?.playbackDone();
              return;
            }
            queuePlaying.current = true;
            const player = new Audio(URL.createObjectURL(next.blob));
            audio.current = player;
            player.onended = () => {
              URL.revokeObjectURL(player.src);
              playNext();
            };
            player.onerror = () => {
              URL.revokeObjectURL(player.src);
              playNext();
            };
            void player.play().catch(() => playNext());
          };
          if (!queuePlaying.current) playNext();
        },
        { scope, session, language: lang, autoplay: auto },
        micId,
        level,
        () => {
          voiceStop.current = undefined;
          setRecording(false);
          setBusy("");
          halt();
          setError("Voice connection ended. Retry or switch to Dictation.");
        },
      );
      voiceStop.current = stream;
      setRecording(true);
    });
  }
  const clear = () => {
    void api("clear", {}).catch((e) => setError((e as Error).message));
    setHistory([]);
    setConversation([]);
    voiceMessages.current.clear();
    newSession(crypto.randomUUID());
    setActive(undefined);
    setDraft("");
    setClarification(undefined);

    halt();
  };
  const picker = (
    <label className="picker">
      <Layers />
      <select
        aria-label="Reporting account"
        disabled={!!busy || recording}
        value={scope}
        onChange={(e) => {
          setScope(e.target.value);
          setDraft("");
          setClarification(undefined);
          setActive(undefined);
          setError("");
          setConversation([]);
          voiceMessages.current.clear();
          newSession(crypto.randomUUID());
        }}
      >
        <option value="">Auto select source</option>
        {accounts.resources.length > 1 && (
          <option value="__all__">All matching accounts</option>
        )}
        {Object.entries(accounts.catalog?.groups || {}).map(([name]) => (
          <option value={"group:" + name} key={"group:" + name}>
            Group · {name}
          </option>
        ))}
        {accounts.resources.map((r) => (
          <option value={r.key} key={r.key}>
            {source[r.source]} · {r.name} · {r.id} · {email(r)}
          </option>
        ))}
      </select>
    </label>
  );
  const language = (
    <label className="picker">
      <Languages />
      <select
        aria-label="Language"
        value={lang}
        disabled={recording || !!busy}
        onChange={(e) => setLang(e.target.value)}
      >
        {Object.entries(langs).map(([v, l]) => (
          <option value={v} key={v}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );
  const refresh = (
    <button
      className="ghost"
      disabled={!!busy}
      onClick={() => task("Discovering accounts", () => load())}
    >
      <RefreshCw /> Refresh
    </button>
  );
  const mic = (
    <button
      disabled={!!busy && !voiceStop.current}
      title={
        speaking
          ? "Interrupt assistant"
          : recording
            ? "Stop listening"
            : "Use microphone"
      }
      aria-label={
        recording
          ? "Stop listening"
          : mode === "voice"
            ? "Start hands-free conversation"
            : "Dictate a question"
      }
      className={"mic " + (recording ? "record" : "")}
      onClick={toggle}
    >
      {recording ? <CircleStop /> : <Mic />}
    </button>
  );
  const voiceMode = (
    <div className="modes" aria-label="Microphone mode">
      {(["voice", "dictate"] as const).map((m) => (
        <button
          key={m}
          type="button"
          disabled={recording || !!busy}
          aria-pressed={mode === m}
          onClick={() => setMode(m)}
        >
          {m === "voice" ? "Hands-free" : "Dictation"}
        </button>
      ))}
    </div>
  );
  const composer = (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        ask(draft);
      }}
    >
      {assistant && (
        <button
          className="icon"
          type="button"
          onClick={toggle}
          disabled={!!busy && !voiceStop.current}
          title={recording ? "Stop listening" : "Use microphone"}
        >
          {recording ? <CircleStop /> : <Mic />}
        </button>
      )}
      <input
        spellCheck={false}
        autoComplete="off"
        dir="auto"
        ref={input}
        maxLength={1200}
        aria-label="Ask a question"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder={
          recording
            ? mode === "voice"
              ? "Listening… Pause to send"
              : "Listening… Stop to review"
            : clarification
              ? "Type your reply…"
              : "Ask in your own words…"
        }
        disabled={!!busy || recording}
      />
      <button
        className="send"
        title="Send question"
        disabled={!draft.trim() || !!busy || recording}
      >
        <ArrowUp />
      </button>
    </form>
  );
  return (
    <div className="shell">
      {menu && (
        <button
          aria-label="Close navigation"
          className="scrim"
          onClick={() => setMenu(false)}
        />
      )}
      <aside className={menu ? "open" : ""}>
        <div className="logo">
          <div>
            <AudioLines />
          </div>
          Voice Agent
        </div>
        <nav>
          {nav.map(([name, Icon], i) => (
            <div key={name}>
              {[0, 6].includes(i) && (
                <div className="navgroup">
                  {i === 0 ? "Workspace" : "Manage"}
                </div>
              )}
              <button
                className={page === name ? "chosen" : ""}
                disabled={!!busy}
                onClick={() => go(name)}
              >
                <Icon />
                {name}
              </button>
            </div>
          ))}
        </nav>
        <div className="mt-auto">
          <button className="engine" onClick={() => go("Settings")}>
            <div>
              <span
                className={"dot " + (status?.ollama === "Ready" ? "" : "warn")}
              />
              {status?.model || "Local model"}
              <ChevronRight />
            </div>
            <small>{status?.ollama || "Checking"} · CPU</small>
          </button>
          <div className="private">
            <ShieldCheck />
            Private workspace
          </div>
        </div>
      </aside>
      <main>
        <div className="top">
          <button className="mobile icon" onClick={() => setMenu(true)}>
            <Menu />
          </button>
          <strong>{page}</strong>
          <div className="ml-auto flex gap-3 items-center">
            <div className="local">
              <span className="dot" /> Local session
            </div>
            <button
              className="icon"
              disabled={recording && !speaking}
              title={
                speaking
                  ? "Stop speaking"
                  : auto
                    ? "Mute speech"
                    : "Enable speech"
              }
              aria-label="Speech output"
              onClick={() => {
                if (speaking) {
                  voiceStop.current?.interrupt();
                  halt();
                } else if (!recording) setAuto(!auto);
              }}
            >
              {speaking ? <CircleStop /> : auto ? <Volume2 /> : <VolumeX />}
            </button>
          </div>
        </div>
        <div className="workspace">
          {(assistant || analytics) && (
            <div className="toolbar">
              {picker}
              {language}
              {assistant && (active || clarification) && (
                <button
                  className="ghost ml-auto"
                  onClick={() => {
                    go(page);
                    newSession(crypto.randomUUID());
                    setDraft("");
                    setConversation([]);
                  }}
                >
                  <MessageSquarePlus /> New chat
                </button>
              )}
            </div>
          )}
          {busy && (
            <div className="loading" role="status">
              <LoaderCircle className="animate-spin" />
              {busy}…
            </div>
          )}
          {error && (
            <div className="error" role="alert">
              <span>{error}</span>
              <button onClick={() => setError("")}>
                <X />
              </button>
            </div>
          )}
          {assistant && recording && (
            <div className="voice-status">
              <span>Microphone active</span>
              <meter
                min="0"
                max="1"
                value={signal}
                aria-label="Microphone level"
              />
              <button
                className="ghost"
                onClick={() => {
                  halt();
                  voiceStop.current?.stop();
                  voiceStop.current = undefined;
                  stop.current?.(true);
                  stop.current = undefined;
                  setRecording(false);
                  setBusy("");
                }}
              >
                End mic
              </button>
              {quiet && (
                <small>
                  Very low input. Check your headset or choose a microphone in
                  Settings.
                </small>
              )}
            </div>
          )}
          {assistant && clarification && (
            <section className="panel space-y-3 mb-5">
              <h3 dir="auto">{clarification.question}</h3>
              {clarification.choices.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {clarification.choices.map((choice) => (
                    <button
                      key={choice.value}
                      className="chip"
                      onClick={() =>
                        clarification.slot === "account"
                          ? ask(
                              lastQuestion || choice.label,
                              undefined,
                              choice.value,
                            )
                          : ask(choice.value)
                      }
                    >
                      {choice.label}
                    </button>
                  ))}
                </div>
              )}
            </section>
          )}
          {assistant && !active && conversation.length === 0 && (
            <section className="home">
              <div className="eyebrow">ALL SYSTEMS ONLINE · MARKETING INTELLIGENCE</div>
              <h1>
                Good evening. What shall we <em>investigate?</em>
              </h1>
              <p>
                Ask by voice or text. If anything is ambiguous, I will ask
                one counter-question with choices from your real accounts —
                never guess.
              </p>
              <div className="hud-readouts" aria-label="Connected accounts">
                {(["ga4", "admob", "ads"] as const).map((src) => {
                  const count = accounts.resources.filter(
                    (r) => r.source === src,
                  ).length;
                  return (
                    <div className="hud-readout" key={src}>
                      <span>{source[src]}</span>
                      <b>{count ? count + (count === 1 ? " account" : " accounts") : "offline"}</b>
                    </div>
                  );
                })}
                <div className="hud-readout">
                  <span>MODEL</span>
                  <b>{status?.model || "local"}</b>
                </div>
              </div>
              <div className="stage">
                <NeuralCore
                  level={level}
                  state={
                    clarification
                      ? "asking"
                      : recording
                        ? "listening"
                        : speaking
                          ? "speaking"
                          : busy.toLowerCase().includes("fetch") ||
                              busy.toLowerCase().includes("checking")
                            ? "fetching"
                            : busy
                              ? "understanding"
                              : "idle"
                  }
                />
                {mic}
              </div>
              <div className="connection-map" aria-label="Connected data sources">
                {([
                  ["ga4", "Google Analytics"],
                  ["ads", "Google Ads"],
                  ["admob", "AdMob"],
                ] as const).map(([source, name]) => {
                  const connected = accounts.resources.some((resource) => resource.source === source);
                  const selectedSource = selected?.source === source;
                  return (
                    <div className={"connection-node" + (connected ? " is-connected" : "") + (selectedSource ? " is-selected" : "")} key={source}>
                      <span className="connection-orb" />
                      <span className="connection-name">{name}</span>
                      <span className="connection-state">{connected ? (selectedSource ? "ACTIVE" : "CONNECTED") : "NOT CONNECTED"}</span>
                    </div>
                  );
                })}
              </div>
              <div className="hint">
                {speaking
                  ? "Speaking · tap to interrupt"
                  : busy
                    ? busy
                    : recording
                      ? mode === "voice"
                        ? "Listening · pause to send · tap to end"
                        : "Tap stop to edit your words"
                      : mode === "voice"
                        ? "Tap to speak · pause for an answer"
                        : "Tap to dictate · review before sending"}
              </div>
              {voiceMode}
              {composer}
              <div className="suggestion-chips">
                {[
                  "How is the app doing?",
                  "AdMob revenue?",
                  "Active users in Voice Changer in 2024",
                  "Users by app version last 28 days",
                ].map((q) => (
                  <button
                    key={q}
                    className="chip"
                    disabled={!!busy || recording}
                    onClick={() => ask(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>
              {!accounts.identities.length && !busy && (
                <button
                  className="connect"
                  onClick={() => go("Google Accounts")}
                >
                  <Plus />
                  Connect your first Google account
                </button>
              )}
            </section>
          )}
          {analytics && page !== "Portfolio" && (
            <Filters
              key={page + scope}
              page={page}
              resource={selected}
              busy={!!busy}
              connect={() => go("Google Accounts")}
              report={(p) => ask("", p)}
            />
          )}
          {page === "Portfolio" && (
            <section className="panel space-y-4">
              <div className="eyebrow">CROSS-SOURCE REPORTING</div>
              <h2>All-account portfolio</h2>
              <p>
                View GA4 revenue, AdMob earnings and Google Ads spend by source
                and currency.
              </p>
              <label>
                Period
                <select
                  value={portfolioPeriod}
                  onChange={(e) => setPortfolioPeriod(e.target.value)}
                >
                  {Object.entries({
                    today: "Today",
                    yesterday: "Yesterday",
                    last7: "Last 7 days",
                    last30: "Last 30 days",
                    last_week: "Last week",
                    this_month: "This month",
                    last_month: "Last month",
                  }).map(([v, t]) => (
                    <option key={v} value={v}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="primary"
                disabled={!!busy || accounts.resources.length === 0}
                onClick={() =>
                  ask(
                    "",
                    {
                      tool: "admob",
                      metric: "revenue",
                      group: "total",
                      action: "summary",
                      period: portfolioPeriod,
                      compare: "none",
                    },
                    "__all__",
                  )
                }
              >
                Run portfolio <ArrowUpRight />
              </button>
              {!accounts.resources.length && (
                <p>Connect and refresh at least one Google account first.</p>
              )}
            </section>
          )}
          {active && !assistant && (
            <div className="space-y-5 mt-6">
              <Result r={active.r} speak={speak} />
            </div>
          )}
          {assistant && conversation.length > 0 && (
            <section className="chat-thread" aria-label="Conversation">
              <div className="agent-live-panel">
                <div className="agent-live-core">
                  <NeuralCore
                    level={level}
                    state={
                      clarification
                        ? "asking"
                        : recording
                          ? "listening"
                          : speaking
                            ? "speaking"
                            : busy.toLowerCase().includes("fetch") || busy.toLowerCase().includes("checking")
                              ? "fetching"
                              : busy
                                ? "understanding"
                                : "idle"
                    }
                  />
                </div>
                <div className="agent-live-details">
                  <div className="eyebrow">VOICE AGENT · LIVE WORKSPACE</div>
                  <strong>{busy || (clarification ? "Waiting for your clarification" : speaking ? "Speaking your answer" : "Ready for your next question")}</strong>
                  <div className="agent-live-connections">
                    {([
                      ["ga4", "GA4"],
                      ["ads", "Google Ads"],
                      ["admob", "AdMob"],
                    ] as const).map(([source, name]) => {
                      const connected = accounts.resources.some((resource) => resource.source === source);
                      return (
                        <span className={"agent-source" + (connected ? " connected" : "")} key={source}>
                          <i />
                          {name}
                        </span>
                      );
                    })}
                  </div>
                </div>
              </div>
              {conversation.map((turn) => (
                <article className="chat-turn" key={turn.id}>
                  <div className="chat-user" dir="auto">{turn.question}</div>
                  {turn.report ? (
                    <div className="chat-assistant">
                      <Result r={turn.report} speak={speak} />
                      {!!turn.report.followups?.length && (
                        <div className="suggestion-chips">
                          {turn.report.followups.map((f) => (
                            <button
                              key={f}
                              className="chip"
                              disabled={!!busy || recording}
                              onClick={() => ask(f)}
                            >
                              {f}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : turn.failure ? (
                    <div className="chat-assistant chat-failure" role="alert">
                      {turn.failure}
                    </div>
                  ) : (
                    <div className="chat-assistant chat-pending" role="status">
                      {busy || "Checking your Google accounts"}…
                    </div>
                  )}
                </article>
              ))}
              {voiceMode}
              {composer}
            </section>
          )}
          {page === "Google Accounts" && (
            <section className="space-y-5">
              <h2>Connected identities</h2>
              <p>
                Sign in through your browser. Accounts appear here automatically
                after consent. If Ads is missing, use Add or reconnect and grant
                Google Ads access, then Refresh; this screen shows each source's
                exact discovery error.
              </p>
              <div className="flex flex-wrap gap-3">
                <button
                  className="primary"
                  disabled={!!busy}
                  onClick={() =>
                    task("Opening Google", async () => {
                      await api("connect", {});
                      setAccounts(await api<Accounts>("accounts"));
                    })
                  }
                >
                  <Plus />{" "}
                  {accounts.identities.length
                    ? "Add or reconnect Google account"
                    : "Sign in with Google"}
                </button>
                {refresh}
              </div>
              {accounts.notice && <p>{accounts.notice}</p>}
              {accounts.refreshing && (
                <p role="status">Discovering reporting resources…</p>
              )}
              {!!accounts.resources.length && (
                <details>
                  <summary>Account aliases and groups</summary>
                  <AccountCatalog
                    resources={accounts.resources}
                    onSaved={() => {
                      void api<Accounts>("accounts")
                        .then(setAccounts)
                        .catch((e) => setError((e as Error).message));
                    }}
                  />
                </details>
              )}
              {!(accounts.oauth ?? status?.oauth) && (
                <div className="panel space-y-3">
                  <h3>Set up Google access</h3>
                  <p>
                    Select Sign in with Google. Choose your Desktop OAuth JSON
                    once in the Windows file picker. Google consent opens in the
                    browser.
                  </p>
                </div>
              )}
              {accounts.identities.map((user) => (
                <article key={user.owner} className="panel space-y-4">
                  <h3>{user.name}</h3>
                  {user.issues.map((issue, i) => (
                    <div className="note" key={i}>
                      {issue}
                    </div>
                  ))}
                  {accounts.resources
                    .filter((x) => x.owner === user.owner)
                    .map((r) => (
                      <button
                        key={r.key}
                        className="row"
                        onClick={() => {
                          setScope(r.key);
                          newSession(crypto.randomUUID());
                          go("Voice Assistant");
                        }}
                      >
                        <div>
                          <b>
                            {source[r.source]} · {r.name}
                          </b>
                          <small>
                            {r.id} · {r.currency} · {r.zone}
                          </small>
                        </div>
                        <ChevronRight />
                      </button>
                    ))}
                  <div className="flex gap-4 flex-wrap">
                    {[false, true].map((revoke) => (
                      <button
                        className="ghost"
                        key={String(revoke)}
                        disabled={!!busy}
                        onClick={() => {
                          if (
                            confirm(
                              revoke
                                ? "Revoke all grants for this Google project and remove this identity?"
                                : "Forget this identity locally? Google access will remain granted.",
                            )
                          )
                            void task("Disconnecting", async () => {
                              setAccounts(
                                await api<Accounts>("disconnect", {
                                  owner: user.owner,
                                  revoke,
                                }),
                              );
                              clear();
                              setScope("");
                            });
                        }}
                      >
                        {revoke ? "Revoke & disconnect" : "Forget locally"}
                      </button>
                    ))}
                  </div>
                </article>
              ))}
            </section>
          )}
          {page === "Session History" && (
            <section className="space-y-4">
              <div className="flex items-center justify-between">
                <h2>This session</h2>
                <button
                  className="ghost"
                  onClick={() =>
                    task("Clearing", async () => {
                      await api("clear", {});
                      clear();
                    })
                  }
                >
                  <Trash2 /> Clear
                </button>
              </div>
              <p>
                The latest 30 answers live in this tab until you reload or clear
                them.
              </p>
              {history.map((h, i) => (
                <button
                  key={i}
                  className="row"
                  onClick={() => {
                    const r = accounts.resources.find(
                      (x) =>
                        x.id === h.r.id &&
                        email(x) === h.r.identity &&
                        x.source === h.r.plan.tool,
                    );
                    setScope(r?.key || "");
                    newSession(crypto.randomUUID());
                    go("Voice Assistant", h);
                  }}
                >
                  <div>
                    {h.q}
                    <small>
                      {h.r.source} · {h.r.range}
                    </small>
                  </div>
                  <ChevronRight />
                </button>
              ))}
            </section>
          )}
          {page === "Diagnostics" && (
            <section className="space-y-5">
              <div className="flex items-center justify-between">
                <div>
                  <h2>Runtime diagnostics</h2>
                  <p>
                    Local process counters and in-memory cache usage. Counters
                    reset when Voice Agent restarts.
                  </p>
                </div>
                {refresh}
              </div>
              <div className="cards">
                <div className="stat">
                  <small>Cached reports</small>
                  <h3>{status?.cache?.entries ?? "—"}</h3>
                </div>
                <div className="stat">
                  <small>Cache payload</small>
                  <h3>
                    {status?.cache
                      ? (status.cache.payload_bytes / 1024).toFixed(1) + " KB"
                      : "—"}
                  </h3>
                </div>
                <div className="stat">
                  <small>Google requests</small>
                  <h3>{status?.google_usage?.requests ?? "—"}</h3>
                </div>
                <div className="stat">
                  <small>Retries</small>
                  <h3>{status?.google_usage?.retries ?? "—"}</h3>
                </div>
                <div className="stat">
                  <small>API errors</small>
                  <h3>{status?.google_usage?.errors ?? "—"}</h3>
                </div>
                <div className="stat">
                  <small>Prefetch</small>
                  <h3>{status?.prefetch_enabled ? "Enabled" : "Disabled"}</h3>
                </div>
                <div className="stat">
                  <small>Neural VAD</small>
                  <h3>
                    {status?.silero_vad ? "Silero ready" : "Energy fallback"}
                  </h3>
                </div>
              </div>
              <div className="panel space-y-3">
                <h3>Pipeline stage timings</h3>
                {Object.entries(status?.timings || {}).map(
                  ([stage, timing]) => (
                    <div className="between" key={stage}>
                      <b>{stage.replaceAll("_", " ")}</b>
                      <span>
                        {timing.last_ms.toFixed(0)} ms last ·{" "}
                        {timing.average_ms.toFixed(0)} ms avg · {timing.samples}{" "}
                        samples
                      </span>
                    </div>
                  ),
                )}
                {!Object.keys(status?.timings || {}).length && (
                  <p>
                    Stage timings appear after the first report or voice turn.
                  </p>
                )}
                <small>
                  Local process measurements; speech playback latency is not
                  measured in the browser.
                </small>
              </div>
              <div className="panel space-y-3">
                <h3>Requests by Google API</h3>
                {Object.entries(status?.google_usage?.by_source || {}).map(
                  ([name, count]) => (
                    <div className="between" key={name}>
                      <b>{name.toUpperCase()}</b>
                      <span>{count}</span>
                    </div>
                  ),
                )}
                {!Object.keys(status?.google_usage?.by_source || {}).length && (
                  <p>No Google API requests recorded in this process.</p>
                )}
              </div>
              <div className="panel space-y-2">
                <div className="between">
                  <h3>Cache retention</h3>
                  <button
                    className="ghost"
                    onClick={() => {
                      if (
                        confirm(
                          "Clear all locally cached report data? Google credentials and account connections will remain.",
                        )
                      ) {
                        void task("Clearing report cache", async () => {
                          await api("cache/clear", {});
                          setStatus(await api<Status>("status"));
                        });
                      }
                    }}
                  >
                    Clear report cache
                  </button>
                </div>
                <p>Oldest cached report: {status?.cache?.oldest || "—"}</p>
                <p>Newest cached report: {status?.cache?.newest || "—"}</p>
                <p>
                  Prefetch:{" "}
                  {status?.prefetch_enabled
                    ? "Active · every " +
                      (status.prefetch_interval_minutes ?? 30) +
                      " minutes (account-count adjusted)."
                    : "Disabled."}
                </p>
                <p>
                  Account discovery:{" "}
                  {status?.background_account_refresh_hours
                    ? "background refresh every " +
                      status.background_account_refresh_hours +
                      " hours; use Refresh for an immediate scan."
                    : "scheduled refresh is disabled in config.json; use Refresh for an immediate scan."}
                </p>
                <p>
                  Prefetch budget: up to {status?.prefetch_budget_daily ?? 1440}{" "}
                  planned report operations per day; interactive use is
                  additional.
                </p>
                <small>
                  These are local process counters and a conservative prefetch
                  budget estimate, not Google's official quota usage or
                  remaining quota. Reports expire from memory when you close the
                  server.
                </small>
              </div>
            </section>
          )}
          {page === "Settings" && (
            <section className="space-y-5">
              <div className="flex items-center justify-between">
                <h2>Local services</h2>
                {refresh}
              </div>
              <div className="panel space-y-5">
                <div className="between">
                  <b>Microphone</b>
                  <select
                    aria-label="Microphone input"
                    value={micId}
                    onChange={(e) => selectMic(e.target.value)}
                  >
                    <option value="">System default</option>
                    {inputs.map((d, i) => (
                      <option value={d.deviceId} key={d.deviceId}>
                        {d.label || "Input " + (i + 1)}
                      </option>
                    ))}
                  </select>
                  <button
                    className="ghost"
                    onClick={() =>
                      task("Checking microphone", async () => {
                        const stream = await openInput("");
                        try {
                          await microphones();
                        } finally {
                          stream.getTracks().forEach((t) => t.stop());
                        }
                      })
                    }
                  >
                    Find microphones
                  </button>
                </div>
                <div className="between">
                  <b>Answer language</b>
                  {language}
                </div>
                <div className="between">
                  <b>Speak answers automatically</b>
                  <button className="ghost" onClick={() => setAuto(!auto)}>
                    {auto ? "On" : "Off"}
                  </button>
                </div>
                {[
                  ["Ollama · " + status?.model, status?.ollama],
                  [
                    "Whisper · " + status?.whisper,
                    status?.stt ? "Model files found" : "Run Models.cmd",
                  ],
                  [
                    "Piper voice files",
                    status?.voices.join(", ") || "Text fallback",
                  ],
                  [
                    "Google OAuth",
                    (accounts.oauth ?? status?.oauth)
                      ? "Configured"
                      : "Select Sign in with Google",
                  ],
                  ["Google Ads API access", "Managed by Google Cloud project"],
                ].map(([k, v]) => (
                  <div className="between" key={k}>
                    <b>{k}</b>
                    <p>{v}</p>
                  </div>
                ))}
              </div>
              <p>
                Model and CPU preferences are in
                %LOCALAPPDATA%\VoiceAgent\config.json. Restart after editing.
                Only matching local voices are used.
              </p>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
