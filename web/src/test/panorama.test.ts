import { describe, expect, it } from "vitest";
import { champMaximal, dimensionsAffichables, geometriePanorama } from "../lib/panorama";

describe("géométrie des panoramas", () => {
  it("photo 360° équirectangulaire (2:1) : sphère complète", () => {
    expect(geometriePanorama(6000, 3000)).toMatchObject({ complet: true, haov: 360, vaov: 180 });
  });
  it("panorama de téléphone faisant le tour complet : 360° horizontal, vertical déduit des proportions", () => {
    const g = geometriePanorama(12000, 1800);            // rapport 6,7
    expect(g).toMatchObject({ complet: false, haov: 360 });
    expect(g.vaov).toBe(54);
    expect(g.minYaw).toBeUndefined();                   // tour complet : rotation libre
    expect(g.maxPitch).toBeCloseTo(27);
  });
  it("panorama partiel : angle limité, regard borné à la zone photographiée", () => {
    const g = geometriePanorama(6000, 2000);            // rapport 3 → ~210°
    expect(g).toMatchObject({ complet: false, haov: 210, vaov: 70, minYaw: -105, maxYaw: 105, minPitch: -35, maxPitch: 35 });
  });
  it("image trop grande pour la carte graphique : réduite en gardant les proportions", () => {
    expect(dimensionsAffichables(16000, 2000, 4096)).toEqual({ largeur: 4096, hauteur: 512, reduite: true });
    expect(dimensionsAffichables(4000, 2000, 4096).reduite).toBe(false);
  });
});

describe("champ de vision sans bandes noires", () => {
  it("téléphone tenu droit : champ horizontal réduit pour rester dans la bande", () => {
    const g = geometriePanorama(12000, 1800);       // 54° de haut
    const tel = champMaximal(g, 412 / 400);
    const bureau = champMaximal(g, 1100 / 500);
    expect(tel).toBeLessThan(bureau);
    // hauteur visible = 2·atan(tan(h/2)/proportion) ≤ 54°
    const vertical = 2 * Math.atan(Math.tan((tel / 2) * Math.PI / 180) / (412 / 400)) * 180 / Math.PI;
    expect(vertical).toBeLessThanOrEqual(54);
  });
  it("photo 360° complète : champ habituel", () => {
    expect(champMaximal(geometriePanorama(6000, 3000), 0.5)).toBe(120);
  });
});
