// Gera os estilos MapLibre do pacote de recursos e os ícones próprios, a partir do @protomaps/basemaps.
//
//   npm ci && node gerar.mjs              grava gerado/<variação>.json e gerado/icones/*.png
//   npm ci && node gerar.mjs --conferir   só confere que o que está no repositório é o que sai daqui
//
// As versões são as do package-lock.json (versão exata e integridade de cada pacote). O gerador em Python não roda
// este script: ele lê o que está em gerado/ e põe no carcara-recursos.tar.gz. Ver docs/ESTILOS.md.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { get_country_name, get_multiline_name, layers, namedFlavor } from "@protomaps/basemaps";
import { Resvg } from "@resvg/resvg-js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(HERE, "gerado");
const BASEMAPS_VERSION = JSON.parse(
  fs.readFileSync(path.join(HERE, "node_modules", "@protomaps", "basemaps", "package.json"), "utf-8"),
).version;

// Os modelos que o aplicativo troca ao carregar o estilo (docs/ESTILOS.md).
const RESOURCES = "{recursos}";
const TILES = "{tiles}";
const SOURCE = "carcara";

// As variações de cor, com o mesmo nome das folhas de ícones. Só `light` e `dark` têm pontos de interesse: elas
// usam a folha do Carcará (sprites/carcara-v4/), que é a de origem com os ícones próprios no fim.
const FLAVORS = {
  light: "Carcará claro",
  dark: "Carcará escuro",
  white: "Carcará branco",
  grayscale: "Carcará cinza",
  black: "Carcará preto",
};
const OWN_SPRITE_FLAVORS = ["light", "dark"];

// Os dois estilos para dirigir: partem de light e dark e trocam cores, larguras e o que aparece. Os cinco acima são
// fundos de mapa de dados (vias quase da cor do chão); estes são para ler a via de relance. Um teste mede o
// contraste (docs/ESTILOS.md, "Estilos para dirigir").
const DRIVING = {
  "dirigir-dia": {
    name: "Carcará dirigir (dia)",
    base: "light",
    theme: {
      earth: "#f3f0ea",
      water: "#8ec9ea",
      park_a: "#d4e8c8",
      park_b: "#b9dca8",
      wood_a: "#d4e8c8",
      wood_b: "#b9dca8",
      buildings: "#d5cec4",
      boundaries: "#7d6b8f",
      ocean_label: "#14486b",
      city_label: "#111111",
      city_label_halo: "#ffffff",
      subplace_label: "#3d3d3d",
      subplace_label_halo: "#ffffff",
      state_label: "#5a5a5a",
      state_label_halo: "#ffffff",
      roads_label_major: "#111111",
      roads_label_major_halo: "#ffffff",
      roads_label_minor: "#333333",
      roads_label_minor_halo: "#ffffff",
    },
    road: { highway: "#f7941d", major: "#ffe066", minor: "#ffffff", track: "#8a5a2b" },
    casing: { highway: "#7a3f00", major: "#7a6000", minor: "#7a7a7a" },
    tunnel: { highway: "#fbd3a0", major: "#fff0b3", minor: "#ececec" },
    shield: "#111111",
    fuel: { text: "#0b3d91", halo: "#ffffff", disc: "#ffffff", ring: "#0b3d91" },
  },
  "dirigir-noite": {
    name: "Carcará dirigir (noite)",
    base: "dark",
    theme: {
      earth: "#14171c",
      water: "#0f3252",
      park_a: "#16261d",
      park_b: "#1a3023",
      wood_a: "#16261d",
      wood_b: "#1a3023",
      buildings: "#252a33",
      boundaries: "#8a93a8",
      ocean_label: "#8fc3ea",
      city_label: "#ffffff",
      city_label_halo: "#000000",
      subplace_label: "#c4c9d1",
      subplace_label_halo: "#000000",
      state_label: "#9aa1ad",
      state_label_halo: "#000000",
      roads_label_major: "#f2f2f2",
      roads_label_major_halo: "#000000",
      roads_label_minor: "#d5d9e0",
      roads_label_minor_halo: "#000000",
    },
    road: { highway: "#ff9e2c", major: "#d9b43c", minor: "#7d8796", track: "#b58a5a" },
    casing: { highway: "#000000", major: "#000000", minor: "#000000" },
    tunnel: { highway: "#8a5a22", major: "#766426", minor: "#454c58" },
    shield: "#ffffff",
    fuel: { text: "#a9cbff", halo: "#000000", disc: "#a9cbff", ring: "#ffffff" },
  },
};
// O que continua aparecendo de ponto de interesse nos estilos para dirigir; o posto tem camada própria.
const DRIVING_POIS = ["aerodrome", "station", "ferry_terminal", "townhall", "toilets", "drinking_water"];
// Rodovia com número longo (BR-040, DF-001): a folha de origem só tem placa até 5 caracteres, e o pacote de origem
// não mostra as maiores. Estas usam a placa de 5 esticada em volta do texto.
const LONG_SHIELD_MAX_CHARS = 8;

// O crédito que o gerador grava em cada pacote (EMBEDDED_ATTRIBUTION em carcara/config.py; um teste confere).
const ATTRIBUTION =
  '<a href="https://www.openstreetmap.org/copyright" target="_blank">&copy; colaboradores do OpenStreetMap</a> | ' +
  '<a href="https://esa-worldcover.org/" target="_blank">&copy; ESA WorldCover project 2020 / Contains modified ' +
  "Copernicus Sentinel data (2020) processed by ESA WorldCover consortium</a>";

// Rótulos em português: o nome em `name:pt` e, na falta, o nome local.
const NAME = ["coalesce", ["get", "name:pt"], ["get", "name"]];

// Prédios em 3D: a partir do zoom 15, crescendo até a altura cheia no 16. Sem `height`, a altura padrão.
// Opacos, e só do 15 para cima, de propósito: com qualquer transparência o MapLibre os desenha em duas passadas, e no
// zoom 14 a tela tem quatro vezes a área do 15 (docs/ESTILOS.md, "Por que os prédios são opacos", com as medidas).
const EXTRUSION_MINZOOM = 15;
const EXTRUSION_OPACITY = 1;
const DEFAULT_HEIGHT = 5;
const EXTRUSION_COLOR = {
  light: "#d6d2cb",
  dark: "#2b2b2e",
  white: "#e4e4e4",
  grayscale: "#d0d0d0",
  black: "#1c1c1c",
};

// Ícones próprios: nome do ícone = `kind` do ponto de interesse. O SVG tem as cores da variação light; para a dark,
// as cores são trocadas por estas (as mesmas dos ícones de origem do mesmo grupo).
const OWN_ICONS = {
  fuel: { group: "transport", dark: { "#d7e4f2": "#202228", "#5c7ed8": "#284db8" } },
  townhall: { group: "civic", dark: { "#dcebfa": "#242425", "#8780ab": "#76767f" } },
};
const ICON_SIZE = 19;

const SHIELD_NETWORKS = ["US:I", "NL:S-road"];
const SHIELD_MAX_CHARS = 5;

// Troca, em qualquer ponto de uma expressão, os nomes que o pacote monta (nome local e nome no idioma, em uma ou
// duas linhas, e o nome de país com recurso ao inglês) pelo NAME. O resto da expressão fica como está.
function replaceNames(value, upstreamNames) {
  if (!Array.isArray(value)) return value;
  if (upstreamNames.has(JSON.stringify(value))) return NAME;
  return value.map((part) => replaceNames(part, upstreamNames));
}

// A lista literal de `kind` do filtro da camada de pontos de interesse.
function poiKinds(layer) {
  const condition = layer.filter.find(
    (part) => Array.isArray(part) && part[0] === "in" && JSON.stringify(part[1]) === '["get","kind"]',
  );
  if (!condition) throw new Error("a camada pois mudou de forma: não achei a lista de kind no filtro");
  return condition[2][1];
}

function adaptPois(layer) {
  const kinds = poiKinds(layer);
  for (const icon of Object.keys(OWN_ICONS)) if (!kinds.includes(icon)) kinds.push(icon);
  // A cor do texto: o posto vai com os transportes (o grupo do ponto de ônibus). A prefeitura já está na lista.
  const color = layer.paint["text-color"];
  const transport = color.findIndex(
    (part) => Array.isArray(part) && JSON.stringify(part).includes('"bus_stop"'),
  );
  if (transport < 0) throw new Error("a camada pois mudou de forma: não achei o grupo de cor dos transportes");
  if (!color[transport][2][1].includes("fuel")) color[transport][2][1].push("fuel");
  // O ícone de cada kind, por extenso: assim a trava de validação confere cada nome contra a folha de ícones.
  const icons = ["match", ["get", "kind"]];
  for (const kind of kinds) icons.push(kind, kind === "station" ? "train_station" : kind);
  icons.push("");
  layer.layout["icon-image"] = icons;
}

function adaptShields(layer) {
  const byLength = (prefix) => {
    const parts = ["match", ["length", ["get", "shield_text"]]];
    for (let chars = 1; chars <= SHIELD_MAX_CHARS; chars++) parts.push(chars, `${prefix}-${chars}char`);
    parts.push("");
    return parts;
  };
  const icons = ["match", ["get", "network"]];
  for (const network of SHIELD_NETWORKS) icons.push(network, byLength(network));
  icons.push(byLength("generic_shield"));
  layer.layout["icon-image"] = icons;
}

function longShields(layer) {
  const length = ["length", ["get", "shield_text"]];
  const filter = layer.filter.filter((part) => !(Array.isArray(part) && part[0] === "<="));
  if (filter.length !== layer.filter.length - 1) throw new Error("a camada roads_shields mudou de forma");
  return {
    ...layer,
    id: "roads_shields_long",
    filter: [...filter, [">", length, SHIELD_MAX_CHARS], ["<=", length, LONG_SHIELD_MAX_CHARS]],
    layout: {
      ...layer.layout,
      "icon-image": `generic_shield-${SHIELD_MAX_CHARS}char`,
      "icon-text-fit": "both",
      "icon-text-fit-padding": [2, 4, 2, 4],
    },
  };
}

function buildings3d(flavor) {
  const height = ["max", ["coalesce", ["get", "height"], DEFAULT_HEIGHT], ["coalesce", ["get", "min_height"], 0]];
  const grow = (value) => ["interpolate", ["linear"], ["zoom"], EXTRUSION_MINZOOM, 0, EXTRUSION_MINZOOM + 1, value];
  return {
    id: "buildings_3d",
    type: "fill-extrusion",
    source: SOURCE,
    "source-layer": "buildings",
    minzoom: EXTRUSION_MINZOOM,
    filter: ["in", ["get", "kind"], ["literal", ["building", "building_part"]]],
    paint: {
      "fill-extrusion-color": EXTRUSION_COLOR[flavor],
      "fill-extrusion-height": grow(height),
      "fill-extrusion-base": grow(["coalesce", ["get", "min_height"], 0]),
      "fill-extrusion-opacity": EXTRUSION_OPACITY,
      "fill-extrusion-vertical-gradient": true,
    },
  };
}

function style(flavor, theme = namedFlavor(flavor)) {
  const all = layers(SOURCE, theme, { lang: "pt" });
  const upstreamNames = new Set([
    JSON.stringify(get_multiline_name("pt", undefined, theme.regular)),
    JSON.stringify(get_country_name("pt")),
  ]);
  for (const layer of all) {
    const layout = layer.layout || {};
    if (layout["text-field"] !== undefined) layout["text-field"] = replaceNames(layout["text-field"], upstreamNames);
    if (layer.id === "pois") adaptPois(layer);
    if (layer.id === "roads_shields") adaptShields(layer);
    // A planta plana vai até onde o 3D começa: opaco, ele cobre os mesmos prédios já no chão.
    if (layer.id === "buildings") layer.maxzoom = EXTRUSION_MINZOOM;
  }
  const text = JSON.stringify(all);
  for (const leftover of ['"name:en"', '"pgf:', "Devanagari"]) {
    if (text.includes(leftover)) throw new Error(`${flavor}: sobrou ${leftover} num rótulo; o pacote mudou de forma`);
  }
  const shields = all.findIndex((layer) => layer.id === "roads_shields");
  if (shields < 0) throw new Error("sumiu a camada roads_shields");
  all.splice(shields + 1, 0, longShields(all[shields]));
  // Os prédios em 3D ficam acima de vias e limites e abaixo de todos os rótulos.
  const firstSymbol = all.findIndex((layer) => layer.type === "symbol");
  all.splice(firstSymbol, 0, buildings3d(flavor));
  const sprites = OWN_SPRITE_FLAVORS.includes(flavor) ? "carcara-v4" : "v4";
  return {
    version: 8,
    name: FLAVORS[flavor],
    metadata: {
      "carcara:variacao": flavor,
      "carcara:esquema": "protomaps-basemap 4",
      "carcara:origem": `@protomaps/basemaps ${BASEMAPS_VERSION}`,
      "carcara:altura_padrao_predios": DEFAULT_HEIGHT,
    },
    sources: { [SOURCE]: { type: "vector", url: TILES, attribution: ATTRIBUTION } },
    glyphs: `${RESOURCES}/fonts/{fontstack}/{range}.pbf`,
    sprite: `${RESOURCES}/sprites/${sprites}/${flavor}`,
    layers: all,
  };
}

const byZoom = (...stops) => ["interpolate", ["exponential", 1.6], ["zoom"], ...stops];
const detail = (kinds, yes, no) => ["match", ["get", "kind_detail"], kinds, yes, no];

// Larguras das vias para dirigir, e a borda de cada classe. A rodovia de pista simples federal e estadual costuma vir
// como `trunk`, que o esquema põe junto das avenidas (`major_road`): aqui ela ganha a cor e a largura de rodovia.
const HIGHWAY_WIDTH = byZoom(3, 0, 6, 1.5, 10, 3, 12, 5, 15, 9, 18, 24);
const MAJOR_WIDTH = byZoom(
  7, 0,
  8, detail(["trunk"], 1.4, 0.8),
  10, detail(["trunk"], 3, 1.6),
  12, detail(["trunk"], 5, 3.2),
  15, detail(["trunk"], 9, 7),
  18, detail(["trunk"], 24, 20),
);
const LINK_WIDTH = byZoom(12, 0, 13, 1.5, 15, 5, 18, 14);
const MINOR_WIDTH = byZoom(11, 0, 12.5, 1, 13, 1.5, 15, 4.5, 18, 16);
const SERVICE_WIDTH = byZoom(13, 0, 15, 2, 18, 9);
const BORDER = {
  highway: byZoom(7, 0, 7.5, 1.2, 18, 2),
  major: byZoom(9, 0, 9.5, 1, 18, 1.8),
  minor: byZoom(12, 0, 12.5, 0.8, 18, 1.5),
};

function driving(variant) {
  const spec = DRIVING[variant];
  const result = style(spec.base, { ...namedFlavor(spec.base), ...spec.theme });
  // Sem prédio em 3D: a via tem de aparecer. A planta plana vale em todos os zooms.
  result.layers = result.layers.filter((layer) => layer.id !== "buildings_3d");
  const find = (id) => {
    const layer = result.layers.find((candidate) => candidate.id === id);
    if (!layer) throw new Error(`sumiu a camada ${id}`);
    return layer;
  };
  delete find("buildings").maxzoom;

  const trunkOr = (colors, kinds) => detail(kinds, colors.highway, colors.major);
  const paint = (ids, values) => {
    for (const id of ids) Object.assign(find(id).paint, values);
  };
  // [sufixo da camada de preenchimento, prefixos com preenchimento e borda]
  for (const [prefix, fill, edge] of [
    ["roads_", spec.road, spec.casing],
    ["roads_bridges_", spec.road, spec.casing],
    ["roads_tunnels_", spec.tunnel, spec.casing],
  ]) {
    const casings = (name) =>
      prefix === "roads_" && name === "major" ? ["roads_major_casing_early", "roads_major_casing_late"]
        : prefix === "roads_" && name === "highway" ? ["roads_highway_casing_early", "roads_highway_casing_late"]
          : [`${prefix}${name}_casing`];
    paint([`${prefix}highway`], { "line-color": fill.highway, "line-width": HIGHWAY_WIDTH });
    paint(casings("highway"), { "line-color": edge.highway, "line-gap-width": HIGHWAY_WIDTH, "line-width": BORDER.highway });
    paint([`${prefix}major`], { "line-color": trunkOr(fill, ["trunk"]), "line-width": MAJOR_WIDTH });
    paint(casings("major"), {
      "line-color": trunkOr(edge, ["trunk"]), "line-gap-width": MAJOR_WIDTH, "line-width": BORDER.major,
    });
    paint([`${prefix}link`], { "line-color": trunkOr(fill, ["motorway_link", "trunk_link"]), "line-width": LINK_WIDTH });
    paint(casings("link"), {
      "line-color": trunkOr(edge, ["motorway_link", "trunk_link"]), "line-gap-width": LINK_WIDTH,
      "line-width": BORDER.major,
    });
    paint([`${prefix}minor`], { "line-color": fill.minor, "line-width": MINOR_WIDTH });
    paint(casings("minor"), { "line-color": edge.minor, "line-gap-width": MINOR_WIDTH, "line-width": BORDER.minor });
  }
  paint(["roads_minor_service"], { "line-color": spec.road.minor, "line-width": SERVICE_WIDTH });
  paint(["roads_minor_service_casing"], {
    "line-color": spec.casing.minor, "line-gap-width": SERVICE_WIDTH, "line-width": BORDER.minor,
  });

  // Estrada de terra de fazenda e trilha larga (`track` no OSM): tracejada, por cima dos caminhos de pedestre.
  const paths = result.layers.indexOf(find("roads_other"));
  result.layers.splice(paths + 1, 0, {
    id: "roads_track",
    type: "line",
    source: SOURCE,
    "source-layer": "roads",
    filter: ["==", ["get", "kind_detail"], "track"],
    paint: { "line-color": spec.road.track, "line-dasharray": [3, 1], "line-width": byZoom(11, 0, 12, 0.8, 15, 2.5, 18, 8) },
  });

  Object.assign(find("roads_labels_major").layout, {
    "text-font": ["Noto Sans Medium"],
    "text-size": ["interpolate", ["linear"], ["zoom"], 11, 11, 14, 14, 18, 17],
  });
  find("roads_labels_major").paint["text-halo-width"] = 2;
  const minorLabels = find("roads_labels_minor");
  minorLabels.minzoom = 14;
  minorLabels.layout["text-size"] = ["interpolate", ["linear"], ["zoom"], 14, 11, 18, 15];
  minorLabels.paint["text-halo-width"] = 1.8;
  for (const id of ["roads_shields", "roads_shields_long"]) {
    find(id).layout["text-size"] = 10;
    find(id).paint["text-color"] = spec.shield;
  }

  const pois = find("pois");
  const kinds = pois.filter.find((part) => Array.isArray(part) && part[0] === "in");
  kinds[2] = ["literal", DRIVING_POIS];
  // Os postos aparecem desde o primeiro zoom em que existem no mapa, acima dos outros pontos de interesse.
  // Um disco atrás do ícone: o da folha escura some no chão escuro. O ícone pode sobrepor rótulo, para não sobrar
  // disco sem ele.
  result.layers.splice(result.layers.indexOf(pois) + 1, 0, {
    id: "pois_fuel_disc",
    type: "circle",
    source: SOURCE,
    "source-layer": "pois",
    minzoom: 13,
    filter: ["==", ["get", "kind"], "fuel"],
    paint: {
      "circle-color": spec.fuel.disc,
      "circle-radius": 13,
      "circle-stroke-color": spec.fuel.ring,
      "circle-stroke-width": 1.5,
    },
  }, {
    id: "pois_fuel",
    type: "symbol",
    source: SOURCE,
    "source-layer": "pois",
    minzoom: 13,
    filter: ["==", ["get", "kind"], "fuel"],
    layout: {
      "icon-image": "fuel",
      "icon-size": 1.1,
      "icon-allow-overlap": true,
      "text-field": NAME,
      "text-font": ["Noto Sans Medium"],
      "text-size": 11,
      "text-anchor": "top",
      "text-offset": [0, 1.3],
      "text-optional": true,
    },
    paint: { "text-color": spec.fuel.text, "text-halo-color": spec.fuel.halo, "text-halo-width": 1.5 },
  });

  result.name = spec.name;
  result.metadata["carcara:variacao"] = variant;
  return result;
}

function icon(name, flavor, density) {
  let svg = fs.readFileSync(path.join(HERE, "icones", `${name}.svg`), "utf-8");
  if (flavor === "dark") {
    for (const [from, to] of Object.entries(OWN_ICONS[name].dark)) svg = svg.replaceAll(from, to);
  }
  const rendered = new Resvg(svg, { fitTo: { mode: "width", value: ICON_SIZE * density } }).render();
  return rendered.asPng();
}

function outputs() {
  const files = {};
  const json = (value) => Buffer.from(`${JSON.stringify(value, null, 2)}\n`, "utf-8");
  for (const flavor of Object.keys(FLAVORS)) files[`${flavor}.json`] = json(style(flavor));
  for (const variant of Object.keys(DRIVING)) files[`${variant}.json`] = json(driving(variant));
  for (const name of Object.keys(OWN_ICONS)) {
    for (const flavor of OWN_SPRITE_FLAVORS) {
      files[`icones/${name}-${flavor}.png`] = icon(name, flavor, 1);
      files[`icones/${name}-${flavor}@2x.png`] = icon(name, flavor, 2);
    }
  }
  return files;
}

const files = outputs();
if (process.argv.includes("--conferir")) {
  const different = Object.entries(files)
    .filter(([name, data]) => {
      const file = path.join(OUT, name);
      return !fs.existsSync(file) || !fs.readFileSync(file).equals(data);
    })
    .map(([name]) => name);
  if (different.length) {
    console.error(`diferente do que está em gerado/: ${different.join(", ")}`);
    process.exit(1);
  }
  console.log(`ok: os ${Object.keys(files).length} arquivos de gerado/ são os que este script produz`);
} else {
  for (const [name, data] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(OUT, name)), { recursive: true });
    fs.writeFileSync(path.join(OUT, name), data);
  }
  console.log(`gravados ${Object.keys(files).length} arquivos em gerado/`);
}
