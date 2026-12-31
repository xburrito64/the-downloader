<script>
  // The song list on paper: white, to save ink, with the forest at its edges. As many pages (A4) as it takes.
  import mascot from "../art/mascot.png";
  import owl from "../art/owl.png";
  import fox from "../art/fox.png";
  import { littleGift, meadow } from "../lib/giftArt.js";
  import { branch, heart, lantern } from "../lib/lanternArt.js";
  import { plural, tint, duration } from "../lib/format.js";
  import { card } from "./card.js";

  const { songs } = card;
  const total = songs.reduce((sum, one) => sum + one.seconds, 0);
  const long = (seconds) => { const m = Math.round(seconds / 60), h = Math.floor(m / 60); return h ? `${plural(h, "hour")}${m % 60 ? ` and ${plural(m % 60, "minute")}` : ""}` : plural(m, "minute"); };
  const date = new Date(`${card.on}T12:00:00`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });

  // A long message takes room from the songs on the first page.
  const lines = card.message ? card.message.split("\n").reduce((sum, line) => sum + Math.max(1, Math.ceil(line.length / 48)), 0) : 0;
  const header = Math.max(376, 190 + lines * 21);
  const size = songs.length <= 18 ? "big" : songs.length <= 36 ? "middle" : "small";
  const height = { big: 33, middle: 36, small: 30 }[size];
  const columns = size === "big" ? 1 : 2;
  const fits = (top) => Math.max(1, Math.floor((1122 - top - 128) / height)) * columns;
  const pages = [];
  for (let from = 0; from < songs.length || !pages.length;) {
    const many = fits(pages.length ? 70 : header);
    pages.push({ from, songs: songs.slice(from, from + many) });
    from += many;
  }
</script>

<div class="desk">
  <div class="bar"><button class="big" onclick={() => window.print()}>Print it</button><p>{plural(pages.length, "page")}, A4. It looks best in colour.</p></div>
  {#each pages as page, number (number)}
    <article class="of-{size}">
      {#if !number}
        <header style:height="{header}px">
          <img class="bough" src={branch(210, 1, 5)} alt=""><i class="string"></i>
          <div class="lamp"><img class="art" src={lantern(false)} alt="">
            <span style:background={tint(card.title)}>{#if card.cover}<img src={card.cover} alt="">{:else if card.liked}<img src={heart()} alt="">{/if}</span></div>
          <img class="owl" src={owl} alt="">
          <div class="words">
            <h1 class:long={card.title.length > 22}>{card.title}</h1>
            {#if card.to || card.from}<h2>{card.to ? `For ${card.to}` : ""}{card.to && card.from ? ", from " : card.from ? "From " : ""}{card.from}</h2>{/if}
            {#if card.message}<p>{card.message}</p>{/if}
          </div>
        </header>
      {:else}<h3>{card.title}</h3>{/if}
      <ol style:--rows={Math.ceil(page.songs.length / columns)} style:--columns={columns} style:--height="{height}px">
        {#each page.songs as song, i (i)}
          <li><b class="n">{page.from + i + 1}</b><span class="t"><b>{song.title}</b>{#if song.artist}<small>{song.artist}</small>{/if}</span><i></i><small>{duration(song.seconds)}</small></li>
        {/each}
      </ol>
      <footer>
        <p>{number + 1 === pages.length ? `${plural(songs.length, "song")}${total ? `, ${long(total)}` : ""}. Wrapped on ${date}.` : `Page ${number + 1} of ${pages.length}`}</p>
        <img class="meadow" src={meadow(266)} alt="">
        <img class="who" style:left="92px" src={mascot} alt=""><img class="who" style:left="612px" src={fox} alt=""><img class="who gift" style:left="556px" src={littleGift(card.paper)} alt="">
      </footer>
    </article>
  {/each}
</div>

<style>
  :global(.sheet), :global(.sheet body), :global(.sheet #app) { height: auto; }
  :global(.sheet body) { overflow: auto; background: #14183f; }
  .desk { display: grid; justify-items: center; gap: 28px; padding: 24px 20px 50px; }
  .bar { display: flex; gap: 20px; align-items: center; color: #c9cdf0; }
  article { position: relative; width: 210mm; height: 297mm; background: #fff; color: #123524; overflow: hidden; box-shadow: 0 8px 0 #0a0c26; print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  article img { image-rendering: pixelated; display: block; }
  header { position: relative; }
  .bough { position: absolute; left: -12px; top: -14px; width: 630px; height: 102px; }
  .string { position: absolute; left: 157px; top: 42px; width: 3px; height: 60px; background: #7d4a2a; }
  .lamp { position: absolute; left: 73px; top: 98px; width: 170px; height: 220px; }
  .lamp .art { width: 170px; height: 220px; }
  .lamp span { position: absolute; left: 20px; top: 55px; width: 130px; height: 130px; overflow: hidden; }
  .lamp span img { width: 100%; height: 100%; object-fit: cover; image-rendering: auto; }
  .owl { position: absolute; left: 392px; top: -4px; width: 48px; height: 48px; }
  .words { position: absolute; left: 292px; right: 56px; top: 118px; }
  h1 { font: 400 58px/.95 var(--font-display); overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  h1.long { font-size: 42px; }
  h2 { font: 400 28px/1.1 var(--font-display); color: #b3316f; margin-top: 8px; }
  .words p { font-size: 15px; line-height: 21px; font-weight: 600; margin-top: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
  h3 { font: 400 30px/1 var(--font-display); padding: 28px 56px 12px; height: 70px; }
  ol { list-style: none; margin: 0; padding: 0 56px; display: grid; grid-auto-flow: column; grid-template: repeat(var(--rows), var(--height)) / repeat(var(--columns), minmax(0, 1fr)); column-gap: 34px; }
  li { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .n { font: 400 24px/1 var(--font-display); color: #b3316f; width: 32px; text-align: right; flex: none; }
  .t { min-width: 0; display: flex; gap: 8px; align-items: baseline; white-space: nowrap; }
  .t b { font-weight: 800; font-size: 16px; overflow: hidden; text-overflow: ellipsis; flex: 0 1 auto; }
  .t small { overflow: hidden; text-overflow: ellipsis; flex: 0 1 auto; }
  small { font-size: 14px; color: #47685a; font-weight: 600; }
  li i { flex: 1 1 12px; min-width: 12px; height: 3px; margin-top: 6px; background: repeating-linear-gradient(to right, #a9cdb8 0 3px, transparent 3px 9px); }
  .of-middle .t, .of-small .t { display: grid; gap: 0; line-height: 1.12; }
  .of-middle .t b { font-size: 14px; } .of-middle small { font-size: 12px; } .of-middle .n { font-size: 21px; }
 .of-small .t b { font-size: 12px; } .of-small small { font-size: 10.5px; } .of-small .n { font-size: 18px; }
  footer { position: absolute; left: 0; right: 0; bottom: 0; height: 118px; }
  footer p { position: absolute; left: 0; right: 0; top: 0; text-align: center; font-weight: 700; font-size: 13px; color: #47685a; }
  .meadow { position: absolute; left: 0; bottom: 0; width: 798px; height: 102px; max-width: none; }
  .who { position: absolute; bottom: 22px; width: 48px; height: 48px; }
  @page { size: A4; margin: 0; }
  @media print {
    :global(.sheet body) { background: #fff; }
    .bar { display: none; }
    .desk { display: block; padding: 0; }
    article { box-shadow: none; break-after: page; height: 296.8mm; }
    article:last-child { break-after: auto; }
  }
</style>
