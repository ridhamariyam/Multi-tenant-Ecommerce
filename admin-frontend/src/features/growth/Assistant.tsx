import { useState } from "react";
import { askAssistant, getAssistant } from "../../api/whatsapp";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const TRY = ["How much did I sell this month?", "What are my best sellers?", "What is running low?"];

/** Pro: the owner asks about their own store. Every number in an answer is the store's own. */
export default function Assistant() {
  const past = useApi(getAssistant, []);
  const action = useAction();
  const [question, setQuestion] = useState("");
  const left = past.data?.left ?? null;

  async function ask(text: string) {
    if (text.trim().length < 2) return;
    if (await action.run(() => askAssistant(text.trim()), null, "Could not answer")) {
      setQuestion("");
      past.reload();
    }
  }

  return (
    <div>
      <PageHeader title="Ask about your store" subtitle="Your sales, orders, best sellers and stock, in plain words" />
      {past.error && <div className="status status-error" role="alert">{past.error}</div>}
      <section className="panel">
        <form className="wa-write" onSubmit={(e) => { e.preventDefault(); void ask(question); }}>
          <label>Your question <input value={question} maxLength={500} placeholder={TRY[0]} disabled={action.busy} onChange={(e) => setQuestion(e.target.value)} /></label>
          <button className="primary" type="submit" disabled={action.busy || left === 0 || question.trim().length < 2}>{action.busy ? "Looking…" : "Ask"}</button>
        </form>
        <div className="filters">{TRY.map((t) => <button key={t} type="button" disabled={action.busy || left === 0} onClick={() => void ask(t)}>{t}</button>)}</div>
        <StatusMessage status={action.status} />
        {left !== null && <p className="muted">{left} of {past.data!.limit} questions left this month. Answers use only your store&apos;s own figures.</p>}
      </section>
      <div aria-live="polite">
        {past.data?.questions.map((q) => (
          <section className="panel" key={q.id}><p className="muted">{q.question}</p><p className="wa-answer">{q.answer}</p></section>
        ))}
      </div>
    </div>
  );
}
