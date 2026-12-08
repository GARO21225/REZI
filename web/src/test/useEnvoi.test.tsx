import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useEnvoi } from "../lib/useEnvoi";

describe("useEnvoi : pas de doublon", () => {
  it("un double clic n'envoie qu'une fois, avec une clé stable", async () => {
    const { result } = renderHook(() => useEnvoi());
    const cles: string[] = [];
    let fin!: () => void;
    const envoi = (cle: string) => { cles.push(cle); return new Promise<void>((ok) => { fin = ok; }); };
    let p1!: Promise<void>;
    act(() => { p1 = result.current.lancer(envoi) as Promise<void>; });
    await act(async () => { await result.current.lancer(envoi); });      // second clic pendant l'envoi : ignoré
    expect(cles).toHaveLength(1);
    expect(result.current.envoi).toBe(true);
    await act(async () => { fin(); await p1; });
    expect(result.current.envoi).toBe(false);
    await act(async () => { const p = result.current.lancer(envoi); fin(); await p; });   // renvoi du même formulaire
    expect(cles[1]).toBe(cles[0]);
    act(() => result.current.nouvelleSaisie());
    await act(async () => { const p = result.current.lancer(envoi); fin(); await p; });
    expect(cles[2]).not.toBe(cles[0]);
    expect(cles[0]).toMatch(/^[0-9a-f]{32}$/);
  });
});
