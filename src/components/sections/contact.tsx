"use client";

import { useEffect, useRef, useState } from "react";
import { site } from "@/lib/site";
import { cn } from "@/lib/utils";
import { Cta } from "../cta";
import { EmailAddress } from "../email";
import { Fade, Rise } from "../reveal";

const NEEDS = ["Website", "Online store", "Web app", "AI tool", "Not sure yet"];
const FIELD =
  "w-full bg-[#11110f]/10 px-4 py-3.5 text-lg text-[#11110f] placeholder:text-[#11110f]/45 outline-none transition-colors focus:bg-[#11110f]/18";

function Clock() {
  const [time, setTime] = useState("");
  useEffect(() => {
    const format = () =>
      setTime(
        new Intl.DateTimeFormat("en-GB", {
          hour: "2-digit",
          minute: "2-digit",
          timeZone: site.timeZone,
        }).format(new Date()),
      );
    const first = setTimeout(format, 0);
    const loop = setInterval(format, 20000);
    return () => {
      clearTimeout(first);
      clearInterval(loop);
    };
  }, []);
  return <span className="tabular-nums">{time || "00:00"}</span>;
}

export function Contact() {
  const [need, setNeed] = useState(NEEDS[0]);
  const [status, setStatus] = useState<"idle" | "sending" | "done" | "error">("idle");
  const [error, setError] = useState("");
  // One idempotency key per submission attempt: double-clicks and network
  // retries reuse it, the server dedupes. A new response starts a new attempt.
  const idemKey = useRef("");
  // When the form appeared. The server drops briefs sent faster than a person types.
  const shownAt = useRef(0);
  useEffect(() => {
    shownAt.current = Date.now();
  }, []);

  // Posts to the same-origin /api/contact (validated + rate-limited server
  // side). Falls back to the visitor's mail app when the API is unreachable
  // or cannot deliver the brief itself.
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    const hpCompany = String(data.get("company") ?? "").trim();
    const hpWebsite = String(data.get("hp_website") ?? "").trim();
    if (hpCompany !== "" || hpWebsite !== "") return; // honeypot
    const payload = {
      name: String(data.get("name") ?? ""),
      email: String(data.get("email") ?? ""),
      need,
      message: String(data.get("message") ?? ""),
      elapsed: Date.now() - shownAt.current,
      company: hpCompany,
      hp_website: hpWebsite,
    };
    const openMail = () => {
      const subject = `New project: ${need}`;
      const body = [
        `Name: ${payload.name}`,
        `Email: ${payload.email}`,
        `Looking for: ${need}`,
        "",
        payload.message,
      ].join("\n");
      window.location.href = `mailto:${site.email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
    };
    if (!idemKey.current) {
      idemKey.current =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    }
    setStatus("sending");
    setError("");
    // Hard timeout: an API that never answers falls back to mail, not a hang.
    const ctrl = new AbortController();
    const timeout = setTimeout(() => ctrl.abort(), 8000);
    try {
      const res = await fetch("/api/contact", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idemKey.current,
        },
        body: JSON.stringify(payload),
        signal: ctrl.signal,
      });
      clearTimeout(timeout);
      idemKey.current = ""; // got an answer: next submit is a fresh attempt
      const json = (await res.json().catch(() => null)) as {
        ok?: boolean;
        error?: string;
        message?: string;
        fallback?: "mail" | boolean;
      } | null;
      if (res.ok && json?.ok) {
        setStatus("done");
        form.reset();
        return;
      }
      if (json?.fallback) {
        openMail();
        setError("We opened your mail app with the brief filled in. Press send there.");
        setStatus("error");
        return;
      }
      if (res.status === 429) {
        setError("Too many tries. Please wait a minute.");
      } else {
        setError(json?.error || "Could not send. Try the email link instead.");
      }
      setStatus("error");
    } catch {
      // Aborted or offline: stop the timer, fall back to the mail app.
      clearTimeout(timeout);
      openMail();
      setStatus("idle");
    }
  }

  return (
    <section id="contact" className="bg-signal py-24 text-[#11110f] md:py-36">
      <div className="shell grid grid-cols-12 gap-x-4 sm:gap-x-8 gap-y-14">
        <div className="col-span-12 flex flex-col justify-between gap-12 lg:col-span-6">
          <div className="flex flex-col gap-5">
            <p className="label flex gap-3">
              <span>08</span>
              <span>Contact</span>
            </p>
            <h2 className="display text-[clamp(3.2rem,9vw,9.5rem)]">
              <Rise>Got a project?</Rise>
              <Rise delay={0.08}>Tell us.</Rise>
            </h2>
          </div>

          <Fade className="flex flex-col gap-8">
            <div className="flex flex-col gap-3">
              <EmailAddress className="wide w-fit text-[clamp(1rem,2.1vw,1.9rem)] break-all underline decoration-2 underline-offset-[0.3em] transition-[font-stretch] duration-500 ease-out-soft [font-stretch:100%] hover:[font-stretch:112%]" />
              <a
                href="https://wa.me/+917973373923?text=Hi%20!%20Synex%20Labs%20"
                target="_blank"
                rel="noopener noreferrer"
                data-cursor="Chat"
                className="wide w-fit text-[clamp(1rem,2.1vw,1.9rem)] underline decoration-2 underline-offset-[0.3em] transition-[font-stretch] duration-500 ease-out-soft [font-stretch:100%] hover:[font-stretch:112%]"
              >
                +91 79733 73923
              </a>
            </div>
            <dl className="label grid max-w-md grid-cols-2 gap-y-2">
              <dt className="opacity-60">Based in</dt>
              <dd>{site.base}</dd>
              <dt className="opacity-60">WhatsApp</dt>
              <dd>
                <a
                  href="https://wa.me/+917973373923?text=Hi%20!%20Synex%20Labs%20"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-4 hover:opacity-75"
                >
                  +91 79733 73923
                </a>
              </dd>
              <dt className="opacity-60">Our time now</dt>
              <dd>
                <Clock /> IST
              </dd>
              <dt className="opacity-60">Reply</dt>
              <dd>Within a day</dd>
            </dl>
          </Fade>
        </div>

        <Fade className="col-span-12 lg:col-span-5 lg:col-start-8" delay={0.1}>
          {/* POST, so a visitor without JavaScript never puts the brief in the URL. */}
          <form
            method="post"
            onSubmit={send}
            className="flex flex-col gap-3"
            noValidate={false}
          >
            {/* Honeypot fields: invisible to users, trap automated bot scripts. */}
            <input
              type="text"
              name="company"
              autoComplete="off"
              tabIndex={-1}
              aria-hidden="true"
              className="absolute h-px w-px overflow-hidden opacity-0 pointer-events-none"
            />
            <input
              type="text"
              name="hp_website"
              autoComplete="off"
              tabIndex={-1}
              aria-hidden="true"
              style={{ position: "absolute", left: "-9999px", display: "none" }}
            />
            <label className="sr-only" htmlFor="name">
              Your name
            </label>
            <input
              id="name"
              name="name"
              required
              minLength={2}
              maxLength={100}
              autoComplete="name"
              placeholder="Your name"
              className={FIELD}
            />
            <label className="sr-only" htmlFor="email">
              Your email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              required
              maxLength={254}
              autoComplete="email"
              inputMode="email"
              placeholder="Your email"
              className={FIELD}
            />

            <fieldset className="py-3">
              <legend className="label mb-3">What do you need?</legend>
              <div className="flex flex-wrap gap-2">
                {NEEDS.map((item) => (
                  <button
                    key={item}
                    type="button"
                    onClick={() => setNeed(item)}
                    aria-pressed={need === item}
                    className={cn(
                      "px-4 py-2.5 font-semibold transition-colors duration-300",
                      need === item
                        ? "bg-[#11110f] text-[#efece4]"
                        : "bg-[#11110f]/10 hover:bg-[#11110f]/22",
                    )}
                  >
                    {item}
                  </button>
                ))}
              </div>
            </fieldset>

            <label className="sr-only" htmlFor="message">
              About the project
            </label>
            <textarea
              id="message"
              name="message"
              required
              minLength={10}
              maxLength={2000}
              rows={5}
              placeholder="A few lines about the project"
              className={cn(FIELD, "resize-none")}
            />
            <Cta type="submit" tone="ink" size="lg" className="mt-2 w-full">
              {status === "sending" ? "Sending…" : "Send the brief"}
            </Cta>
            <p aria-live="polite" className="label min-h-5 text-[#11110f]/70">
              {status === "done"
                ? "Brief received. We reply within a day."
                : status === "error"
                  ? error
                  : ""}
            </p>
          </form>
        </Fade>
      </div>
    </section>
  );
}
