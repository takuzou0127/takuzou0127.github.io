# 作戦の地図（ピン留めのページ）の書き換え方

ページ：https://claude.ai/artifact/QeSf4pagD8DfBv83EyXZ2G（Artifact の型「Data」。拓造さんの claude.ai の左の欄にピン留め・非公開）

毎週日曜の朝（見張りの⑨の後）に、数字だけ書き換える。ページの HTML（files/index.html）は触らない。

1. 4つの JSON を作る（形は下）。値は拓造さんの画面（ev-both.py は 12/21 に止めた）・最新の終値・cloud-memory.md の最新の保有と入金から
   - position.json：`[{date, total, base:655676, deposits:<12/19以降の入金の合計>, next_item, next_price, ev, phase, phase_conf, phase_words}]`
   - holdings.json：銘柄ごとに `{ticker, name, role, held, avg, price, value, pnl, target, upside, ev, rank}`（値の無い所は null）
     - **target・upside・ev は、人数のそろった平均目標で出す**（12/20 深夜に変更。検索の要約から拾った少数の目標は使わない）。日本株はみんかぶ「証券アナリスト予想」の画面（拓造さんが日曜に送る）の平均・日付・人数・3か月の向き：「¥10,003（みんかぶ 12/20・18人・3か月横ばい）」。**持ち株（村田・TEL・SK）は 12/27 から米国版 Yahoo「Analysis」の画面に替わった**（主に来年度の1株利益の動き。目標の平均が写っていれば使う）。画面の無い銘柄は signals-private の ev_ranking.json の平均を使い「集計 12/19」と書く。古いと分かっている物は「未確定」
     - position.json の ev は、持ち株の日付付きの期待値を金額で重み付けした値（目標の無い投信・現金は0点として入れる）
   - gear.json：`[{order, item, price}]`（買った機材は外し、order を詰める）
   - ranking.json：**自動更新は 12/21 に止めた。新しい画面の無い行は 12/19 のまま、日付を書く。2027-02-17 を過ぎたら60日より古いので使わない。** signals-private（非公開）の ev_ranking.json の all の上位10社＋持ち株・ねらい目の行 `{rank, ticker, name(日本語), mark(保有/ねらい目/空), price, target(平均), upside, prob, ev, analysts}`（datasets/ranking）
   - events.json：`[{date:"YYYY-MM-DD", what}]`（events.md から。終わった日はページが自動で隠す）
2. 変わったファイルだけ Artifact の publish（url＝上、asset: true、file_path）で上げ、返ってきた `/_blob/<id>` を ArtifactData の update で `datasets/<名前>` の `source.url` と `updated: {at: 今のUTC, by: "Claude"}` に書く（if_version は get で読んだ version）
3. 古い blob は Artifact の delete（url と path＝古い id）で消してよい
4. 通知には「作戦の地図を書き換えた」と1行
