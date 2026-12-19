# 作戦の地図（ピン留めのページ）の書き換え方

ページ：https://claude.ai/artifact/QeSf4pagD8DfBv83EyXZ2G（Artifact の型「Data」。拓造さんの claude.ai の左の欄にピン留め・非公開）

毎週日曜の朝（見張りの⑨の後）に、数字だけ書き換える。ページの HTML（files/index.html）は触らない。

1. 4つの JSON を作る（形は下）。値は ev-both.py・最新の終値・cloud-memory.md の最新の保有と入金から
   - position.json：`[{date, total, base:655676, deposits:<12/19以降の入金の合計>, next_item, next_price, ev, phase, phase_conf, phase_words}]`
   - holdings.json：銘柄ごとに `{ticker, name, role, held, avg, price, value, pnl, target, upside, ev, rank}`（値の無い所は null）
   - gear.json：`[{order, item, price}]`（買った機材は外し、order を詰める）
   - ranking.json：ev_ranking.json の all の上位10社＋持ち株・ねらい目の行 `{rank, ticker, name(日本語), mark(保有/ねらい目/空), price, target(平均), upside, prob, ev, analysts}`（datasets/ranking）
   - events.json：`[{date:"YYYY-MM-DD", what}]`（events.md から。終わった日はページが自動で隠す）
2. 変わったファイルだけ Artifact の publish（url＝上、asset: true、file_path）で上げ、返ってきた `/_blob/<id>` を ArtifactData の update で `datasets/<名前>` の `source.url` と `updated: {at: 今のUTC, by: "Claude"}` に書く（if_version は get で読んだ version）
3. 古い blob は Artifact の delete（url と path＝古い id）で消してよい
4. 通知には「作戦の地図を書き換えた」と1行
