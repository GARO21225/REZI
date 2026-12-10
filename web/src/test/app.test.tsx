import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { montant } from "../lib/api";
import { prixPrincipal, type Bien } from "../lib/types";
import { Badge, Etat } from "../components/ui";

describe("formatage", () => {
  it("affiche les montants en FCFA sans décimales et les devises étrangères", () => {
    expect(montant(150000000).replace(/\s/g, " ")).toBe("150 000 000 FCFA");
    expect(montant(99.5, "EUR").replace(/\s/g, " ")).toBe("99,5 €");
    expect(montant(null)).toBe("—");
  });
  it("choisit le prix selon le mode", () => {
    const b = { mode: "location", loyer_mensuel: 300000, prix_vente: 1 } as Bien;
    expect(prixPrincipal(b)).toBe(300000);
    expect(prixPrincipal({ ...b, mode: "location_saisonniere", prix_nuit: 25000 } as Bien)).toBe(25000);
  });
});

describe("composants", () => {
  it("affiche les erreurs comme une alerte", () => {
    render(<Etat erreur="Service indisponible"><p>contenu</p></Etat>);
    expect(screen.getByRole("alert")).toHaveTextContent("Service indisponible");
    expect(screen.queryByText("contenu")).toBeNull();
  });
  it("n'interprète jamais une donnée comme du HTML", () => {
    render(<MemoryRouter><Badge>{"<img src=x onerror=alert(1)>"}</Badge></MemoryRouter>);
    expect(document.querySelector("img")).toBeNull();
  });
});
