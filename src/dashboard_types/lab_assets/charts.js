// Draw only computed samples. The line connecting them is a visual guide.
const byId = id => document.getElementById(id);
const number = (x, places = 4) => Math.abs(x) < 1e-13 ? (0).toFixed(places)
  : Math.abs(x) >= 1e5 || Math.abs(x) < 10 ** -places ? x.toExponential(2) : x.toFixed(places);
const signed = x => (x > 1e-13 ? "+" : "") + number(x);
const lambdaText = x => Number(x.toPrecision(7)).toString();
const percent = x => (100 * x).toFixed(1) + "%";
const caption = (id, text) => { byId(id).textContent = text; };
const press = (node, active) => node.setAttribute("aria-pressed", String(active));
const stream = i => "S" + (i + 1);

function motif(key) {
  const pos = {
    pair: [[8,13],[36,13]], bias: [[8,13],[36,13]],
    triangle: [[8,21],[22,5],[36,21],[8,21]], chain: [[4,13],[16,13],[28,13],[40,13]]
  }[key] || [[6,18],[22,7],[38,18]];
  return `<svg viewBox="0 0 44 26" aria-hidden="true">
    <polyline points="${pos.join(' ')}"/>
    ${pos.map(([x,y],i) => `<circle cx="${x}" cy="${y}" r="${key === 'bias' && i === 0 ? 6 : 3.3}" fill="currentColor"/>`).join('')}
  </svg>`;
}

function drawCurve(rows, field, selected, pin, title) {
  const svg = byId("curve");
  const w = Math.max(svg.clientWidth, 240), h = Math.max(svg.clientHeight, 150);
  const left = 57, right = w - 12, top = 12, end = h - 26;
  const values = rows.map(r => r[field]);
  const min = Math.min(...values, 0), max = Math.max(...values, 0);
  const size = max - min > 0 ? max - min : 1;
  const limit = rows.at(-1).lambda;
  const x = lam => left + (right - left) * (lam / limit);
  const y = value => end - (end - top) * ((value - min) / size);
  const axis = (x1,y1,x2,y2,style) => `<path d="M${x1} ${y1}L${x2} ${y2}" ${style}/>`;
  const text = (x,y,value,anchor) => `<text x="${x}" y="${y}" text-anchor="${anchor}">${value}</text>`;
  let ticks = "";
  for (let i = 0; i <= 4; ++i) {
    const v = min + size * (i / 4);
    const lam = limit * (i / 4);
    ticks += axis(left,y(v),right,y(v),'stroke="#dce5df"') +
      text(left - 9,y(v) + 4,Math.abs(v) >= 1e5 || Math.abs(v) < .001 && v !== 0 ? v.toExponential(1) : Number(v.toPrecision(3)), "end") +
      text(x(lam),h-5,Number(lam.toPrecision(3)), i === 4 ? "end" : "middle");
  }
  const path = rows.map((r,i) => `${i ? 'L' : 'M'}${x(r.lambda)} ${y(values[i])}`).join("");
  const marker = (index, color, r) => {
    const a = x(rows[index].lambda), b = y(values[index]);
    return axis(a,b,a,end,`stroke="${color}" stroke-width="1.5" stroke-dasharray="4 4"`) +
        `<circle cx="${a}" cy="${b}" r="${r}" stroke="white" stroke-width="2.5" fill="${color}"/>`;
  };
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("aria-label", `${title} over coupling λ from zero to ${limit}. Selected ${number(values[selected])} at λ = ${lambdaText(rows[selected].lambda)}. Use the coupling slider to move.`);
  svg.innerHTML = `<defs><linearGradient id="shade" x2="0" y2="1">
    <stop stop-color="#1a9e86" stop-opacity=".22"/><stop offset="1" stop-color="#1a9e86" stop-opacity=".02"/>
    </linearGradient></defs><g font-family="Arial, sans-serif" font-size="12" fill="#516562">${ticks}</g>
    <path fill="url(#shade)" d="${path} L${right} ${y(0)} L${left} ${y(0)} Z"/>
    <path fill="none" stroke="#007365" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" d="${path}"/>
    ${marker(pin,"#b34829",7)} ${marker(selected,"#00675d",6)}`;
  return mouse => (mouse - svg.getBoundingClientRect().left - left) / (right - left) * limit;
}

// Each edge marginal is a joint distribution over the two policies. Its
// product-of-marginals reference must be recomputed at the same λ.
function drawPair(pair, scope, active, gap, onSelect) {
  const [a,b] = scope.map(stream);
  const nr = pair.length, nc = pair[0].length;
  const marginalA = pair.map(row => row.reduce((x,y) => x+y, 0));
  const marginalB = pair[0].map((_,j) => pair.reduce((x,row) => x + row[j],0));
  const heat = byId("heat");
  heat.classList.toggle("dense", nc > 3);
  heat.style.gridTemplateColumns = `auto repeat(${nc}, minmax(0, 1fr))`;
  heat.style.gridTemplateRows = `auto repeat(${nr}, 1fr)`;
  function explain() {
    const i = Math.floor(active/nc), j = active%nc;
    const product = marginalA[i] * marginalB[j];
    const conditional = marginalA[i] > 0 ? percent(pair[i][j] / marginalA[i]) : "undefined (zero mass)";
    caption("explain", `Given ${a} = ${i}, the chance of ${b} = ${j} is ${conditional}. Under independence this cell would hold ${percent(product)} of the joint mass.`);
  }
  function label(text) {
    const el = document.createElement("span");
    el.textContent = text;
    heat.append(el);
  }
  heat.replaceChildren();
  label("↓ / →");
  pair[0].forEach((_,j) => label(`${b} · ${j}`));
  const buttons = [];
  pair.forEach((row,i) => {
    label(`${a} · ${i}`);
    row.forEach((p,j) => {
      const val = gap ? p - marginalA[i] * marginalB[j] : p;
      const strength = Math.min(1, Math.sqrt(Math.abs(val) / (gap ? .25 : .5)));
      const color = val < -1e-13 ? [162, 60, 31] : [0, 95, 83];
      const rgb = color.map((c,k) => Math.round(c * strength + [239,245,241][k] * (1-strength)));
      const button = document.createElement("button");
      const index = buttons.length;
      button.style.backgroundColor = `rgb(${rgb.join(',')})`;
      const luminance = rgb.map(v => v/255 <= .04045 ? v/3294.6 : ((v/255+.055)/1.055)**2.4);
      button.style.color = .2126*luminance[0]+.7152*luminance[1]+.0722*luminance[2] < .179 ? "white" : "black";
      const digits = nc > 3 ? 2 : 3;
      button.textContent = Math.abs(val) < 10**-digits && Math.abs(val) > 1e-13
        ? (val < 0 ? "−" : "") + (digits === 2 ? "<.01" : "<.001") : number(val,digits);
      button.title = `${a} = ${i}, ${b} = ${j}, ${gap ? "gap" : "probability"} ${number(val,7)}`;
      button.setAttribute("aria-label",button.title);
      button.onclick = () => {
        active = index;
        buttons.forEach((el,k) => press(el,k === index));
        explain();
        onSelect(index);
      };
      press(button,index === active);
      buttons.push(button);
      heat.append(button);
    });
  });
  explain();
}
