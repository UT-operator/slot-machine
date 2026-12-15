// 브라우저 버전(slot-machine.html)의 규칙을 파이썬 버전과 맞춰 보는 검사. tests/test_web.py 가 부른다.
//   node tests/web_check.js slot-machine.html 파이썬이_만든_정답.json
"use strict";
const fs = require("fs");
const vm = require("vm");

const [page, answersPath] = process.argv.slice(2);
const html = fs.readFileSync(page, "utf8");
const scripts = {};
for (const match of html.matchAll(/<script id="(\w+)">([\s\S]*?)<\/script>/g)) scripts[match[1]] = match[2];
const answers = JSON.parse(fs.readFileSync(answersPath, "utf8"));

const failures = [];
let checks = 0;
function check(ok, message) {
  checks += 1;
  if (!ok) failures.push(message);
}
const close = (a, b, delta) => Math.abs(a - b) <= delta;

class MemoryStorage {
  constructor() { this.data = new Map(); }
  getItem(key) { return this.data.has(key) ? this.data.get(key) : null; }
  setItem(key, value) { this.data.set(key, String(value)); }
  removeItem(key) { this.data.delete(key); }
}

/** 새로 불러온 게임 코드. 부를 때마다 처음 상태 */
function load() {
  const context = vm.createContext({ console, Math, JSON, Date, setTimeout, clearTimeout, TextEncoder, TextDecoder });
  const names = "fill, Rng, ROWS, COLS, SIX, SHAPES, WEIGHTS, SYMBOL_NAMES, rollGrid, sixGrid, findWin, Bet, BETS, Game, multiply, " +
    "rewards, Estimate, symbolOdds, Store, Options, OPTION_ROWS, PAGES, GOALS, DEFAULT_GOALS, RecordBook, RESET, WebLever, Reels, " +
    "App, A, CFG, TEXTS, WEB, NO_TIER, pyRound, g, pct, number, percent, pyFixed, rasterCircle, rasterLine, " +
    "rasterPolygon, rasterEllipse, rasterRoundRect, Rect, nearestSteps, smoothExpand, vignettePixels, SIZE";
  return vm.runInContext(`${scripts.settings}\n${scripts.game}\n;({ ${names} })`, context);
}

// ---------------------------------------------------------------- 당첨 판정
{
  const js = load();
  for (const { grid, bonus, expected } of answers.wins) {
    const win = js.findWin(grid, bonus);
    const got = win === null ? null : win.lines.map(line => [line.kind, line.symbol, line.multiplier,
      line.cells.map(([r, c]) => r * js.COLS + c).sort((a, b) => a - b)]);
    check(JSON.stringify(got) === JSON.stringify(expected), `당첨 판정이 다름: ${JSON.stringify(grid)} 보너스 ${bonus}\n  파이썬 ${JSON.stringify(expected)}\n  웹     ${JSON.stringify(got)}`);
  }
  for (const [coins, multiplier, top, expected] of answers.multiply) {
    check(js.multiply(coins, multiplier, top) === expected, `곱하기 반올림이 다름: ${coins} x ${multiplier}`);
  }
}

// ---------------------------------------------------------------- 픽셀 도형 (pygame.draw 와 같은 점)
{
  const js = load();
  const draw = {
    circle: (fill, [x, y, r]) => js.rasterCircle(fill, x, y, r),
    line: (fill, [x1, y1, x2, y2, w]) => js.rasterLine(fill, x1, y1, x2, y2, w),
    polygon: (fill, points) => js.rasterPolygon(fill, points),
    ellipse: (fill, [x, y, w, h]) => js.rasterEllipse(fill, x, y, w, h),
    roundRect: (fill, [x, y, w, h, width, radius]) => js.rasterRoundRect(fill, new js.Rect(x, y, w, h), width, radius),
  };
  const wrong = {};
  for (const { kind, size, args, pixels } of answers.drawings) {
    const got = new Set();
    draw[kind]((x, y, w, h) => {
      for (let yy = Math.max(0, y); yy < Math.min(size, y + h); yy++) {
        for (let xx = Math.max(0, x); xx < Math.min(size, x + w); xx++) got.add(yy * size + xx);
      }
    }, args);
    const same = got.size === pixels.length && pixels.every(p => got.has(p));
    check(same, `${kind} ${JSON.stringify(args)}: 웹 ${got.size}점 / pygame ${pixels.length}점`);
    if (!same) wrong[kind] = (wrong[kind] || 0) + 1;
  }
  if (Object.keys(wrong).length) console.log("도형이 다름:", JSON.stringify(wrong));
}

// ---------------------------------------------------------------- 같은 난수, 같은 입력이면 App도 파이썬과 똑같이 움직인다
for (const { numbers, inputs, frames, trace, records, settings, chosen } of answers.appTraces) {
  const js = load();
  Object.assign(js.CFG, settings);
  let used = 0;
  const rng = new js.Rng(0);
  rng.next = () => numbers[used++];
  const heard = [];
  let pulled = false;
  const lever = { status: "none", connected: false, poll: () => { const was = pulled; pulled = false; return was; },
                  unlock: () => heard.push("unlock"), start: async () => {} };
  const book = new js.RecordBook(new js.Store(new MemoryStorage()));
  const options = new js.Options(new js.Store(new MemoryStorage()));
  Object.assign(options.values, chosen);
  options.apply();
  const app = new js.App({ options, records: book, rng, lever,
                           sounds: { play: name => heard.push(name), wake() {} } });
  const got = [];
  let last = null, next = 0;
  for (let frame = 0; frame < frames; frame++) {
    for (; next < inputs.length && inputs[next][0] === frame; next++) {
      const action = inputs[next][1];
      if (action === "LEVER") pulled = true;
      else if (action.startsWith("BET")) app.chooseBet(Number(action.slice(3)));
      else app.handle(js.A[action]);
    }
    app.update(1 / 60);
    const game = app.game;
    const state = [app.state, app.betIndex, game ? game.coins : null, game ? game.spins : null,
                   app.shownCoins, app.popped, app.oddsOpen, app.showStats, app.danger];
    const key = JSON.stringify(state);
    if (heard.length || key !== last) {
      got.push([frame, ...state, heard.splice(0)]);
      last = key;
    }
  }
  const at = trace.findIndex((row, i) => JSON.stringify(row) !== JSON.stringify(got[i]));
  check(at === -1 && got.length === trace.length,
        `App이 파이썬과 다르게 움직임 (${at}번째 변화)\n  파이썬 ${JSON.stringify(trace[at])}\n  웹     ${JSON.stringify(got[at])}`);
  check(used === numbers.length, `App이 쓴 난수 개수가 다름: 웹 ${used} / 파이썬 ${numbers.length}`);
  const today = book.today.map(r => [r.number, r.coins, r.tier, r.spins, r.reason, r.bet]);
  check(JSON.stringify(today) === JSON.stringify(records), `App이 남긴 기록이 다름\n  파이썬 ${JSON.stringify(records)}\n  웹     ${JSON.stringify(today)}`);
  check(trace.length > 300 && records.length > 8, `App 비교가 너무 짧음: 변화 ${trace.length}번, 기록 ${records.length}개`);
}

// ---------------------------------------------------------------- 그림 늘이기 (pygame.transform.scale / smoothscale)
{
  const js = load();
  for (const [sw, sh, dw, dh, xs, ys] of answers.scalings.nearest) {
    const gotX = Array.from(js.nearestSteps(sw, dw)), gotY = Array.from(js.nearestSteps(sh, dh));
    check(JSON.stringify(gotX) === JSON.stringify(xs) && JSON.stringify(gotY) === JSON.stringify(ys),
          `가까운 점 늘이기가 다름 ${sw}x${sh} → ${dw}x${dh}`);
  }
  for (const [sw, sh, dw, dh, pixels, expected] of answers.scalings.smooth) {
    const got = Array.from(js.smoothExpand(Uint8ClampedArray.from(pixels), sw, sh, dw, dh));
    const bad = got.filter((v, i) => v !== expected[i]).length;
    check(got.length === expected.length && bad === 0, `부드러운 늘이기가 다름 ${sw}x${sh} → ${dw}x${dh}: ${bad}곳`);
  }
  const rgb = Buffer.from(answers.scalings.vignette, "base64");
  const rgba = js.vignettePixels();
  let bad = 0;
  for (let i = 0, j = 0; i < rgb.length; i += 3, j += 4) {
    if (rgb[i] !== rgba[j] || rgb[i + 1] !== rgba[j + 1] || rgb[i + 2] !== rgba[j + 2]) bad += 1;
  }
  check(rgba.length === js.SIZE[0] * js.SIZE[1] * 4 && bad === 0, `가장자리 어둠이 다름: ${bad}점`);
}

// ---------------------------------------------------------------- 숫자와 글자 (파이썬 반올림, str.format)
{
  const js = load();
  for (const [v, number, percent, pct, fixed2, gText] of answers.formats) {
    const got = [js.number(v), js.percent(v), js.pct(v), js.pyFixed(v, 2), js.g(v)];
    check(JSON.stringify(got) === JSON.stringify([number, percent, pct, fixed2, gText]),
          `숫자 글자가 다름 ${v}: 웹 ${JSON.stringify(got)} / 파이썬 ${JSON.stringify([number, percent, pct, fixed2, gText])}`);
  }
  const [cases, values] = answers.fills;
  for (const [template, expected] of cases) {
    check(js.fill(template, values) === expected, `fill이 다름 ${JSON.stringify(template)}: 웹 ${JSON.stringify(js.fill(template, values))} / 파이썬 ${JSON.stringify(expected)}`);
  }
  const options = new js.Options(new js.Store(new MemoryStorage()));
  for (const [key, choice, shown] of answers.shownAll) {
    options.values[key] = choice;
    options.apply();
    check(options.shown(key) === shown, `설정 글이 다름 ${key}=${choice}: 웹 ${options.shown(key)} / 파이썬 ${shown}`);
    options.values[key] = js.OPTION_ROWS[key].default;
    options.apply();
  }
}

// ---------------------------------------------------------------- 릴 움직임
{
  const js = load();
  for (const { isSix, stops, distance, scroll } of answers.reels) {
    const reels = new js.Reels(answers.idle, { grid: answers.idle, isSix }, false);
    check(JSON.stringify(reels.stopTimes.map(v => +v.toFixed(9))) === JSON.stringify(stops.map(v => +v.toFixed(9))), `릴 멈추는 시각이 다름 (666 ${isSix})`);
    check(JSON.stringify(reels.distance) === JSON.stringify(distance), `릴이 내려오는 거리가 다름 (666 ${isSix}): ${reels.distance} / ${distance}`);
    for (const [col, t, value] of scroll) {
      check(close(reels.scroll(col, t), value, 1e-9), `릴 위치가 다름: ${col}번 릴 ${t}초 ${reels.scroll(col, t)} / ${value}`);
    }
  }
}

// ---------------------------------------------------------------- 같은 난수를 주면 파이썬과 똑같은 판이 나온다
{
  const js = load();
  js.CFG.JACKPOT_CHANCE = answers.replay.jackpot;
  js.CFG.LUCKY_CHANCE = answers.replay.lucky;
  const numbers = answers.replay.numbers;
  let used = 0;
  const rng = new js.Rng(0);
  rng.next = () => numbers[used++];
  for (const [index, spins, coins, played, reason, grid] of answers.replay.games) {
    const game = new js.Game(rng, js.BETS[index]);
    let last = null;
    while (!game.isOver && game.spins < spins) last = game.pull();
    if (!game.isOver) game.stop();
    const got = [index, spins, game.coins, game.spins, game.endReason, last.grid];
    check(JSON.stringify(got) === JSON.stringify([index, spins, coins, played, reason, grid]),
          `같은 난수인데 판이 다름\n  파이썬 ${JSON.stringify([index, spins, coins, played, reason])}\n  웹     ${JSON.stringify(got.slice(0, 5))}`);
  }
  check(used === answers.replay.used, `쓴 난수 개수가 다름: 웹 ${used} / 파이썬 ${answers.replay.used}`);
}
{
  // 한두 번 돌리고 멈추는 손님은 평균적으로 건 칩보다 조금 더 가져간다
  const js = load();
  const rng = new js.Rng(5);
  for (const bet of js.BETS) {
    let total = 0;
    for (let i = 0; i < 20000; i++) {
      const game = new js.Game(rng, bet);
      while (!game.isOver && game.spins < 2) game.pull();
      total += game.coins;
    }
    const ratio = total / 20000 / bet.coins;
    check(ratio > 1 && ratio < 1.6, `두 번 하고 멈출 때 평균: 배팅 ${bet.coins} ${ratio.toFixed(3)}`);
    let six = 0;
    for (let i = 0; i < 20000; i++) six += new js.Game(rng, bet).pull().isSix ? 1 : 0;
    check(close(six / 20000, bet.risk, 0.012), `첫 666 확률이 다름: 배팅 ${bet.coins} ${six / 20000}`);
  }
}

// ---------------------------------------------------------------- 설정 화면의 어림값과 확률판
{
  const js = load();
  const estimate = new js.Estimate();
  while (!estimate.isReady) estimate.work();
  js.BETS.forEach((bet, i) => {
    check(close(estimate.bestReturn(bet), answers.best[i], 0.06), `평균 어림값이 다름: 배팅 ${bet.coins} ${estimate.bestReturn(bet).toFixed(3)} / ${answers.best[i].toFixed(3)}`);
  });
  const shapes = estimate.shapeOdds();
  for (const [kind, value] of Object.entries(answers.shapes)) {
    check(close(shapes[kind], value, 0.012), `모양 확률이 다름: ${kind} ${shapes[kind]} / ${value}`);
  }
  check(JSON.stringify(js.symbolOdds().map(v => v.toFixed(6))) === JSON.stringify(answers.symbols.map(v => v.toFixed(6))), "그림 확률이 다름");
}

// ---------------------------------------------------------------- 설정 (F2)
{
  let js = load();
  const storage = new MemoryStorage();
  let options = new js.Options(new js.Store(storage));
  check(JSON.stringify(Object.keys(js.OPTION_ROWS).sort()) === JSON.stringify(answers.optionKeys.sort()), `설정 이름이 파이썬과 다름: ${Object.keys(js.OPTION_ROWS)}`);
  for (const [key, choices, value] of answers.optionChoices) {
    const row = js.OPTION_ROWS[key];
    check(row && JSON.stringify(row.choices) === JSON.stringify(choices), `${key}의 고를 수 있는 값이 다름`);
    check(row && row.default === value, `${key}의 처음 값이 다름: ${row && row.default} / ${value}`);
    check(row && options.shown(key) === answers.shown[key], `${key}가 보이는 글이 다름: ${row && options.shown(key)} / ${answers.shown[key]}`);
  }
  // 목표 코인
  options.step("goal_3", -1);
  check(js.CFG.MAX_COINS === 950 && options.goals[3] === 950, `1등 목표를 내리면 950: ${options.goals}`);
  for (let i = 0; i < 60; i++) options.step("goal_3", -1);
  check(options.goals[3] > options.goals[2], "1등 목표는 2등보다 커야 함");
  for (let i = 0; i < 60; i++) options.step("goal_0", 1);
  check(options.goals.every((v, i, all) => i === 0 || all[i - 1] < v), `목표는 낮은 것부터 커야 함: ${options.goals}`);
  check(js.rewards.tierFor(options.goals[0]) === js.CFG.REWARD_TIERS[0][1], "바뀐 목표로 등급을 매김");
  const saved = options.goals;
  check(JSON.stringify(new js.Options(new js.Store(storage)).goals) === JSON.stringify(saved), "목표 코인이 저장됨");
  options.reset(0);
  check(js.CFG.MAX_COINS === js.DEFAULT_GOALS[js.DEFAULT_GOALS.length - 1], "처음 값으로 되돌리면 최고 코인도 돌아옴");
  // 확률
  const risk = js.BETS[1].risk;
  options.step("risk_1", 1);
  check(close(js.BETS[1].risk, risk + 0.01, 1e-12), "666 확률을 올리면 배팅에 바로 적용");
  for (let i = 0; i < 200; i++) options.step("risk_1", 1);
  check(js.BETS[1].risk === 0.9, "666 확률은 끝(90%)에서 멈춤");
  options.step("weight_6", 1);
  check(js.WEIGHTS[6] === 0.6, `그림 비율이 바로 적용: ${js.WEIGHTS[6]}`);
  options.step("luck", 1);
  check(js.CFG.LUCKY_CHANCE === 0.01, "행운이 바로 적용");
  options.step("tone", 1);
  options.step("tone", 1);
  options.step("tone", 1);
  check(options.get("tone") === Object.keys(js.TEXTS.TONES)[0], "말투는 끝에서 처음으로 돌아감");
  // 깨지거나 꼬인 저장
  for (const text of ["", "{", "[]", '{"tone": "없는 말투", "title": 3}', '{"risk_0": 7, "luck": true, "weight_0": "x"}',
                      '{"goal_0": 300, "goal_1": 100, "goal_2": 500, "goal_3": 999}', '{"goal_0": 20, "goal_1": 30, "goal_2": 40, "goal_3": 50}']) {
    js = load();
    const broken = new MemoryStorage();
    broken.setItem("slot-machine/options", text);
    options = new js.Options(new js.Store(broken));
    check(JSON.stringify(options.values) === JSON.stringify(js.Options.defaults()), `깨진 설정은 처음 값으로: ${text}`);
  }
  // 말투와 조작 안내
  js = load();
  options = new js.Options(new js.Store(new MemoryStorage()));
  check(options.word("PRESS_START").includes("스페이스바"), "조작 안내가 들어감");
  check(options.word("PRESS_START", true).includes("레버"), "레버가 있으면 레버로 안내");
  check(options.word("없는 글자") === "", "없는 글자는 빈칸");
}

// ---------------------------------------------------------------- 기록
{
  const js = load();
  const storage = new MemoryStorage();
  let day = new Date(2026, 11, 15, 10, 0, 0);
  const book = new js.RecordBook(new js.Store(storage), () => day);
  book.add(120, 3, "멈춤", 50);
  book.add(0, 5, "666", 30);
  book.add(40, 1, js.RESET, 50);
  check(JSON.stringify(book.chips()) === "[80,120]", `받은 칩과 준 칩: ${book.chips()}`);
  const again = new js.RecordBook(new js.Store(storage), () => day);
  check(JSON.stringify(again.chips()) === "[80,120]", "기록이 저장되어 다시 켜도 남음");
  check(again.add(300, 2, "멈춤", 10).number === 4, "번호는 이어서 매김");
  check(book.add(10, 1, "멈춤", 10).number === 5, "다른 창에서 적은 기록과 번호가 겹치지 않음");
  const stats = book.stats();
  check(stats.played === 4 && stats.best === 300 && stats.tiers["3등"] === 1, `오늘 기록: ${JSON.stringify(stats)}`);
  day = new Date(2026, 11, 16, 9, 0, 0);
  check(book.stats().played === 0 && book.add(5, 1, "멈춤", 10).number === 1, "날짜가 바뀌면 번호를 새로 매김");
  const file = book.csv();
  const lines = file.text.slice(1).split("\r\n").filter(Boolean);
  check(file.text.startsWith("\ufeff") && lines.length === 7 && lines[0] === "날짜,번호,시각,코인,등급,돌린 횟수,끝난 이유,배팅",
        `CSV 모양: ${lines[0]} 외 ${lines.length}줄`);
  check(lines[1] === "2026-12-15,1,10:00:00,120,4등,3,멈춤,50", `CSV 줄: ${lines[1]}`);
  // 저장이 막힌 브라우저
  const blocked = { getItem() { throw new Error("막힘"); }, setItem() { throw new Error("막힘"); }, removeItem() {} };
  const quiet = new js.RecordBook(new js.Store(blocked), () => day);
  check(quiet.warning === js.WEB.STORAGE_BLOCKED, "저장이 막히면 알려줌");
  quiet.add(10, 1, "멈춤", 10);
  check(quiet.stats().played === 1 && quiet.warning !== null, "저장이 막혀도 이번 실행 동안은 기록이 보임");
}

// ---------------------------------------------------------------- 게임 진행 (화면 없이)
function makeApp(js, extra = {}) {
  const store = new js.Store(new MemoryStorage());
  const options = new js.Options(store);
  return new js.App({ options, records: new js.RecordBook(store), rng: new js.Rng(7), ...extra });
}
function waitUntil(app, ...states) {
  for (let i = 0; i < 10000; i++) {
    if (states.includes(app.state)) return true;
    app.update(0.02);
  }
  return false;
}
{
  const js = load();
  const app = makeApp(js);
  const { A } = js;
  // 배팅 고르기
  check(app.shownCoins === js.BETS[0].coins, "처음에는 첫 번째 배팅");
  app.handle(A.STOP);
  check(app.shownCoins === js.BETS[1].coins, "엔터로 다음 배팅");
  app.handle(A.LEFT);
  app.handle(A.LEFT);
  check(app.bet === js.BETS[js.BETS.length - 1], "끝을 넘으면 반대쪽으로");
  app.update(js.CFG.BET_TIMEOUT);
  check(app.bet === js.BETS[0], "배팅만 바꿔두고 떠나면 처음 배팅으로");
  // 여러 판
  let finished = 0;
  for (let n = 0; n < 300; n++) {
    app.chooseBet(n % 3);
    app.handle(A.PULL);
    for (;;) {
      if (!waitUntil(app, "decide", "result")) { check(false, `멈춤: ${app.state}`); break; }
      if (app.state === "result") break;
      if (app.game.spins >= 1 + (n % 4)) app.handle(A.STOP);
      else app.handle(A.PULL);
    }
    finished += 1;
    check(app.lastRecord.bet === js.BETS[n % 3].coins, "기록에 배팅이 남음");
    check(app.lastRecord.coins === app.game.coins, "기록의 코인이 판의 코인과 같음");
    app.update(js.CFG.RESULT_HOLD);
    app.handle(A.STOP);
    check(app.state === "attract" && app.bet === js.BETS[0], "결과 뒤에는 대기 화면, 배팅은 처음으로");
  }
  check(app.records.stats().played === finished, `기록 수: ${app.records.stats().played} / ${finished}`);
  // 게임오버 뒤 같은 배팅으로 바로 다시
  app.chooseBet(2);
  js.CFG.RISK_MAX = 1;
  const sure = app.bet.with({ risk: 1, step: 0 });
  js.BETS[2] = sure;
  app.handle(A.PULL);
  check(waitUntil(app, "result") && app.result.isSix, "666이면 바로 끝");
  check(app.danger === 1, "666이면 방이 가장 붉다");
  app.update(js.CFG.GAMEOVER_HOLD);
  app.handle(A.PULL);
  check(app.state === "spin" && app.game.bet === sure, "게임오버 뒤에는 같은 배팅으로 바로 다시 시작");
}
{
  // 여러 줄이 한 줄씩 터진다
  const js = load();
  const app = makeApp(js);
  const grid = [[5, 1, 2, 3, 0], [5, 5, 5, 0, 1], [5, 0, 5, 1, 3]];     // 가로, 세로, 대각선
  const real = js.Game.prototype.roll;
  js.Game.prototype.roll = function () { return [grid, js.findWin(grid, this.bet.bonus)]; };
  js.BETS[0] = js.BETS[0].with({ risk: 0, step: 0 });
  app.handle(js.A.PULL);
  waitUntil(app, "reveal");
  const seen = new Map();
  while (app.state === "reveal") {
    seen.set(app.popped, app.shownCoins);
    app.handle(js.A.PULL);                // 터지는 중에는 무시
    app.update(0.02);
  }
  js.Game.prototype.roll = real;
  check(JSON.stringify([...seen.keys()]) === "[1,2,3]", `세 줄이 차례로 터짐: ${[...seen.keys()]}`);
  check(JSON.stringify([...seen.values()]) === "[15,23,34]", `코인이 줄마다 오름: ${[...seen.values()]}`);
  check(app.state === "decide" && app.game.coins === 34, "다 터지면 고르는 화면");
}
{
  // 설정 화면
  const js = load();
  const app = makeApp(js);
  const { A } = js;
  app.handle(A.MENU);
  check(app.menuOpen, "F2로 설정 열기");
  app.handle(A.DOWN);
  app.handle(A.RIGHT);
  check(app.options.get("tone") === Object.keys(js.TEXTS.TONES)[1], "말투 바꾸기");
  app.handle(A.ODDS);
  check(app.menuPage === 1 && app.menuRow === 0, "Tab으로 다음 장");
  app.hold(A.RIGHT, 0.4 + 9 * 0.05 + 0.001);
  check(close(js.BETS[0].risk, js.CFG.BETS[0][1] + 0.10, 1e-9), `누르고 있으면 계속 바뀜: ${js.BETS[0].risk}`);
  app.hold(null, 0.1);
  app.menuRow = app.menuRows.length;
  app.handle(A.STOP);
  check(close(js.BETS[0].risk, js.CFG.BETS[0][1], 1e-12), "이 장을 처음 값으로");
  app.handle(A.ODDS);
  app.menuRow = app.menuRows.findIndex(row => row.key === "luck");
  const before = app.estimate.total;
  for (let i = 0; i < 400; i++) app.update(0.02);
  check(app.estimate.isReady && before <= app.estimate.total, "어림값을 조금씩 계산");
  app.handle(A.RIGHT);
  check(!app.estimate.isReady, "행운을 바꾸면 어림값을 다시 계산");
  app.handle(A.ODDS);
  check(app.menuPage === 3 && app.menuCount === 2, "마지막 장은 되돌리기 줄이 없음");
  const files = [];
  app.download = (name, text) => files.push([name, text]);
  app.menuRow = 1;
  app.handle(A.RIGHT);
  check(files.length === 0 && app.notice.text === js.WEB.NOTHING_TO_SAVE, "기록이 없으면 저장하지 않음");
  app.handle(A.MENU);
  app.handle(A.PULL);
  waitUntil(app, "decide", "result");
  if (app.state === "decide") app.handle(A.STOP);
  app.handle(A.SAVE);
  check(files.length === 1 && files[0][0].endsWith(".csv") && files[0][1].split("\r\n").length === 3, "Ctrl+S로 기록 내려받기");
  app.update(4);
  check(app.notice === null, "안내 글은 잠깐만");
  app.handle(A.MENU);
  app.update(js.CFG.MENU_TIMEOUT);
  check(!app.menuOpen, "설정을 켜둔 채 잊어도 저절로 닫힘");
}
{
  // 레버 (웹 시리얼에서 온 글자)
  const js = load();
  const lever = new js.WebLever(null);
  check(!lever.supported && !lever.connected, "웹 시리얼이 없으면 레버 없음");
  lever.read("READY");
  lever.read("POS:150");
  check(lever.connected && lever.position === 1, "위치는 0~1");
  lever.read("PULL");
  lever.read("PULL");
  check(lever.poll() === true && lever.poll() === false, "당김은 한 번에 가져감");
  lever.read("JAM");
  check(lever.status === "jam" && lever.connected, "걸림");
  const sent = [];
  lever._writer = { write: bytes => { sent.push(new TextDecoder().decode(bytes)); return Promise.resolve(); } };
  lever.unlock();
  check(sent.join("") === "U\n", "잠금 풀기 신호");
  // 레버로 하는 진행
  const app = makeApp(js, { lever });
  lever.read("READY");
  lever.read("PULL");
  sent.length = 0;
  app.update(0.01);
  check(app.state === "spin", "레버를 당기면 시작");
  check(sent.length === 0, "도는 동안은 레버를 잠가 둔다");
  waitUntil(app, "decide", "result");
  app.update(js.CFG.RESULT_HOLD + 0.1);      // 결과 화면이면 잠금이 풀릴 때까지 기다린다
  app.update(0.01);
  check(sent.join("") === "U\n", `다시 당길 수 있으면 잠금을 푼다 (${app.state})`);
}
{
  // 가짜 포트로 연결 과정
  const js = load();
  function fakePort(lines, { hello = true } = {}) {
    const chunks = lines.map(line => new TextEncoder().encode(line));
    let opened = false, closed = false;
    const port = {
      opened: () => opened, closed: () => closed,
      async open() { opened = true; },
      async close() { closed = true; },
      readable: {
        getReader() {
          let i = 0, cancel = null;
          return {
            read: () => (i < chunks.length ? Promise.resolve({ value: chunks[i++], done: false })
              : hello ? new Promise(resolve => { cancel = () => resolve({ done: true }); port.unplug = cancel; })
                : new Promise(resolve => { cancel = () => resolve({ done: true }); })),
            cancel: async () => { if (cancel) cancel(); },
            releaseLock() {},
          };
        },
      },
      writable: { getWriter: () => ({ write: async () => {}, releaseLock() {} }) },
    };
    return port;
  }
  const good = fakePort(["RE", "ADY\nPOS:30\n", "PULL\n"]);
  const serial = { getPorts: async () => [good], addEventListener() {}, requestPort: async () => good };
  const lever = new js.WebLever(serial);
  (async () => {
    await lever.start();
    check(lever.connected && lever.position === 0.3, `예전에 허락한 레버에 바로 연결: ${lever.status}`);
    await new Promise(resolve => setTimeout(resolve, 10));
    check(lever.poll() === true, "연결 뒤 당김을 받음");
    good.unplug();
    await new Promise(resolve => setTimeout(resolve, 10));
    check(lever.status === "lost" && good.closed(), "뽑히면 끊김으로 표시하고 포트를 닫음");
    const other = fakePort(["hello\n"], { hello: false });
    const silent = new js.WebLever({ getPorts: async () => [], addEventListener() {}, requestPort: async () => other });
    const found = await Promise.race([silent.choose(), new Promise(resolve => setTimeout(() => resolve("시간 초과"), 7000))]);
    check(found === false && other.closed() && silent.status === "none", `레버가 아닌 장치는 닫고 넘어감: ${found}`);
    const cancelled = new js.WebLever({ getPorts: async () => [], addEventListener() {}, requestPort: async () => { throw new Error("취소"); } });
    check(await cancelled.choose() === null, "고르는 창을 닫으면 아무 일 없음");
  })().then(finish, error => { failures.push(String(error && error.stack || error)); finish(); });
}

function finish() {
  if (failures.length) {
    console.log(`실패 ${failures.length}개 / 검사 ${checks}개`);
    for (const failure of failures.slice(0, 40)) console.log("- " + failure);
    process.exit(1);
  }
  console.log(`OK ${checks}`);
}
