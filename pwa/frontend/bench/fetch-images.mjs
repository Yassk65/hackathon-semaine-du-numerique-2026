// Dev : télécharge un jeu de photos de rue de Ouagadougou (Wikimedia Commons) pour évaluer le floutage.
// Les images restent locales (bench/images/, ignoré par git) : uniquement pour mesurer la détection.
import { mkdirSync, writeFileSync, existsSync } from "node:fs";

const OUT = new URL("./images/", import.meta.url);
mkdirSync(OUT, { recursive: true });
const T = "https://thumb.wikimedia.org/wikipedia/commons/thumb/";
const images = {
  "awakening.jpg": `${T}b/b8/Awakening_in_Ouaga.jpg/1280px-Awakening_in_Ouaga.jpg`,
  "boutiquier.jpg": `${T}1/1e/Boutiquier_transportant_du_pain.jpg/1280px-Boutiquier_transportant_du_pain.jpg`,
  "berger.jpg": `${T}9/9e/Berger_dans_les_rues_de_Ouagadougou.jpg/1280px-Berger_dans_les_rues_de_Ouagadougou.jpg`,
  "circulation.jpg": `${T}3/30/Circulation_dans_les_rues_de_Ouagadougou.jpg/1280px-Circulation_dans_les_rues_de_Ouagadougou.jpg`,
  "circulation1.jpg": `${T}2/25/Circulation_dans_les_rues_de_Ouagadougou1.jpg/1280px-Circulation_dans_les_rues_de_Ouagadougou1.jpg`,
  "cortege.jpg": `${T}a/a2/Cort%C3%A8ge_dans_une_ville_africaine.jpg/1280px-Cort%C3%A8ge_dans_une_ville_africaine.jpg`,
  "motos.jpg": `${T}1/1d/Circulation_des_motos_dans_les_rues_de_Ouagadougou.jpg/1280px-Circulation_des_motos_dans_les_rues_de_Ouagadougou.jpg`,
  "femme.jpg": `${T}d/d9/Femme_transportant_sa_fille_et_leurs_bagages_%C3%A0_Ouagadougou.jpg/1280px-Femme_transportant_sa_fille_et_leurs_bagages_%C3%A0_Ouagadougou.jpg`,
  "rue2004.jpg": "https://upload.wikimedia.org/wikipedia/commons/5/5f/July_2004_Ouagadougou_streets_2.jpg",
  "ouaga4.jpg": `${T}7/74/Ouagadougou-bf_%284%29.JPG/1280px-Ouagadougou-bf_%284%29.JPG`,
};
for (const [name, url] of Object.entries(images)) {
  const dst = new URL(name, OUT);
  if (existsSync(dst)) continue;
  const r = await fetch(url, { headers: { "User-Agent": "laabal-hackathon-bench/1.0 (evaluation floutage)" } });
  if (!r.ok) {
    console.log("échec", name, r.status);
    continue;
  }
  writeFileSync(dst, Buffer.from(await r.arrayBuffer()));
  console.log("ok", name);
  await new Promise((res) => setTimeout(res, 800));
}
