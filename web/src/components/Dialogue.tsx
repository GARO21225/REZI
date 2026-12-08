import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { Bouton, Champ, classeSaisie } from "./ui";

/**
 * Fenêtres de dialogue REZI (Radix Dialog, MIT) — remplacent confirm() et prompt() du navigateur :
 * accessibles (focus gardé dans la fenêtre, Échap, retour du focus), stylées, et avec de vrais champs.
 *   const { confirmer, saisir } = useDialogue();
 *   if (await confirmer({ titre: "Retirer ce bien ?", danger: true })) …
 *   const v = await saisir({ titre: "Résilier", champs: [{ nom: "date_fin", libelle: "Date de fin", type: "date", requis: true }] });
 */
export interface ChampDialogue { nom: string; libelle: string; type?: "text" | "date" | "number" | "textarea"; requis?: boolean; valeur?: string }
interface Demande {
  titre: string; message?: ReactNode; bouton?: string; danger?: boolean; champs?: ChampDialogue[];
  resoudre: (v: Record<string, string> | boolean | null) => void;
}
const Contexte = createContext<{
  confirmer: (o: Omit<Demande, "resoudre" | "champs">) => Promise<boolean>;
  saisir: (o: Omit<Demande, "resoudre">) => Promise<Record<string, string> | null>;
} | null>(null);

export function useDialogue() {
  const c = useContext(Contexte);
  if (!c) throw new Error("useDialogue hors de DialogueProvider");
  return c;
}

export function DialogueProvider({ children }: { children: ReactNode }) {
  const [demande, setDemande] = useState<Demande | null>(null);
  const [valeurs, setValeurs] = useState<Record<string, string>>({});
  const reponse = useRef<Record<string, string> | boolean | null>(null);

  const ouvrir = useCallback((o: Omit<Demande, "resoudre">) => new Promise<Record<string, string> | boolean | null>((resoudre) => {
    reponse.current = o.champs ? null : false;
    setValeurs(Object.fromEntries((o.champs ?? []).map((c) => [c.nom, c.valeur ?? ""])));
    setDemande({ ...o, resoudre });
  }), []);
  const confirmer = useCallback((o: Omit<Demande, "resoudre" | "champs">) => ouvrir(o) as Promise<boolean>, [ouvrir]);
  const saisir = useCallback((o: Omit<Demande, "resoudre">) => ouvrir(o) as Promise<Record<string, string> | null>, [ouvrir]);
  const fermer = () => { demande?.resoudre(reponse.current); setDemande(null); };
  const valider = (e: React.FormEvent) => {
    e.preventDefault();
    reponse.current = demande?.champs ? valeurs : true;
    fermer();
  };

  return (
    <Contexte.Provider value={{ confirmer, saisir }}>
      {children}
      <Dialog.Root open={!!demande} onOpenChange={(o) => { if (!o) fermer(); }}>
        <Dialog.Portal>
          <Dialog.Overlay className="rezi-voile fixed inset-0 z-50 bg-encre-950/60 backdrop-blur-[2px]" />
          <Dialog.Content className="rezi-boite fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-stone-200 bg-white p-6 shadow-2xl shadow-encre-950/20 outline-none"
            aria-describedby={demande?.message ? undefined : undefined}>
            {demande && (
              <form onSubmit={valider} className="space-y-4">
                <div className="flex items-start justify-between gap-4">
                  <Dialog.Title className="font-display text-xl font-semibold text-encre-950">{demande.titre}</Dialog.Title>
                  <Dialog.Close className="-mr-2 -mt-1 grid h-9 w-9 shrink-0 place-items-center rounded-full text-stone-500 outline-none transition-colors hover:bg-stone-100 focus-visible:ring-2 focus-visible:ring-ambre-400" aria-label="Fermer">
                    <X size={18} />
                  </Dialog.Close>
                </div>
                {demande.message && <Dialog.Description className="text-sm leading-relaxed text-stone-600">{demande.message}</Dialog.Description>}
                {demande.champs?.map((c, i) => (
                  <Champ key={c.nom} libelle={c.libelle + (c.requis ? " *" : "")}>
                    {c.type === "textarea"
                      ? <textarea autoFocus={i === 0} required={c.requis} rows={3} className={classeSaisie} value={valeurs[c.nom] ?? ""}
                          onChange={(e) => setValeurs({ ...valeurs, [c.nom]: e.target.value })} />
                      : <input autoFocus={i === 0} required={c.requis} type={c.type ?? "text"} inputMode={c.type === "number" ? "decimal" : undefined}
                          className={classeSaisie} value={valeurs[c.nom] ?? ""} onChange={(e) => setValeurs({ ...valeurs, [c.nom]: e.target.value })} />}
                  </Champ>
                ))}
                <div className="flex justify-end gap-2 pt-1">
                  <Dialog.Close asChild><Bouton type="button" variante="secondaire">Annuler</Bouton></Dialog.Close>
                  <Bouton type="submit" variante={demande.danger ? "danger" : "primaire"} autoFocus={!demande.champs}>{demande.bouton ?? "Confirmer"}</Bouton>
                </div>
              </form>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </Contexte.Provider>
  );
}
