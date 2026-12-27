// Horloge du bot MACD (Cloudflare Workers, gratuit). GitHub saute souvent ses passages programmés : ce worker lui
// en demande un après chaque bougie M15. Il ne lit aucun prix et n'envoie aucun message : c'est bot.py qui décide.
// Déclencheur (Settings > Trigger events > Cron) : 1,6,16,21,31,36,46,51 * * * *   (1 min après chaque M15, puis un secours)
// Secret (Settings > Variables and Secrets) : GITHUB_TOKEN = jeton GitHub « fine-grained », dépôt macd-bot seulement,
// droit « Actions : Read and write ».
const PASSAGE = "https://api.github.com/repos/Leandre99/macd-bot/actions/workflows/signaux.yml/dispatches";

export default {
  async scheduled(event, env) {
    const r = await fetch(PASSAGE, {
      method: "POST",
      headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "horloge-macd", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main" }),
    });
    if (r.status !== 204) throw new Error(`GitHub a refusé (${r.status}) ${(await r.text()).slice(0, 200)}`);
    console.log("passage GitHub demandé");
  },
  async fetch() {
    return new Response("Horloge du bot MACD active.");
  },
};
