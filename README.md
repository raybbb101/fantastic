# タンポポAR 🌼

手のひらにタンポポを咲かせて、綿毛を吹くと部屋じゅうに舞い、夢のタンポポ畑に入りこむ AR アプリです。
ブラウザだけで動き、Chrome から「アプリをインストール」でホーム画面に追加できます（PWA）。

**アプリ:** https://raybbb101.github.io/fantastic/

## あそびかた

1. 「はじめる」を押して、カメラ（と、あとでマイク）を許可します。
2. カメラに **手のひら** を映します。
3. 「**タンポポ**」または「**ダンディライオン**」と言います。
   - 🎤 **押して話す** ボタンを押しているあいだだけ音声を聞きます。
   - 声を出しにくい場所では 🌼 **タンポポ** ボタンを押すだけでも OK。
4. 手のひらに種が舞い降り → 芽が出て → 葉が広がり → つぼみ → 花 → 綿毛 と育ちます。
5. 綿毛になったら息を吹きかけます。
   - 🎤 **押して息を吹く** を押しながらスマホのマイクに「ふーっ」。強く吹くほどたくさん飛びます。
   - または 🌬️ **ふーっ** ボタン。
6. 綿毛が部屋じゅうを舞ったあと、まわりが夢のタンポポ畑に変わります。スマホを動かすと 360° 見回せます。

右上の 🔄 で前後のカメラを切り替えられます。

## しくみ

| 機能 | 使っている技術 |
| --- | --- |
| カメラ映像 | `getUserMedia`（背面カメラ優先） |
| 手のひらの位置 | MediaPipe Hand Landmarker（端末内で処理、映像は外部に送りません） |
| 3D 表示 | three.js（WebGL）、カメラ映像から明るさと色を推定してライティング |
| 部屋に固定 | 端末の向きセンサー（`deviceorientation`）で 3DoF の空間固定 |
| 音声 | Web Speech API（押している間だけ認識、日本語モデル） |
| 息の検出 | マイク音量＋低音域の比率・スペクトル平坦度で「ふーっ」を判定 |
| インストール | Web App Manifest ＋ Service Worker（一度読み込んだモデルはオフラインでも利用可） |

音声認識は Chrome の仕組み上ネット接続が必要です。それ以外（手の検出、息の検出、3D）は端末内で動きます。

## 3D モデル（Blender 製）

種・苗・タンポポ（葉、茎、つぼみ、花、総苞、花托、綿毛）と夢の草原は、すべて Blender 5.0 の Python スクリプトで作っています。
実物の寸法（花の直径 約3.5cm、綿毛の球 約4cm、種 約1.2cm＋冠毛）で、葉の「ギザギザが根元向き」の形、舌状花の先の5つの歯、
外側の総苞片が反り返る形、冠毛の細い枝毛まで再現しています。

| ファイル | 内容 |
| --- | --- |
| `blender/textures.py` | 花びら・葉・冠毛などのテクスチャを手続き的に描画 |
| `blender/dlib.py` | タンポポの各部位を作るモデリングライブラリ |
| `blender/build_assets.py` | `assets/seed.glb` `sprout.glb` `dandelion.glb` を書き出し |
| `blender/build_field.py` | 夢のタンポポ畑を Cycles で 360° パノラマにレンダリング |
| `blender/post_field.py` | パノラマの仕上げ（かすみ・光のにじみ・色調）→ `assets/field.jpg` |
| `blender/preview.py` | 確認用のプレビューレンダリング |

つぼみ ⇄ 開花、総苞の反り返りは glTF のシェイプキー（モーフターゲット）で、綿毛の 170 個の種は Blender で配置した位置にインスタンス表示しています。

### 作り直すには

```sh
python3.11 -m venv bvenv && bvenv/bin/pip install bpy pillow scipy   # Blender 5.0 を Python から使う
bvenv/bin/python blender/textures.py
bvenv/bin/python blender/build_assets.py
bvenv/bin/python blender/build_field.py 4096 48   # 4K パノラマ（CPU で数十分）
bvenv/bin/python blender/post_field.py -1.2
```

## ローカルで動かす

```sh
python3 -m http.server 8080
# http://localhost:8080/        … 通常
# http://localhost:8080/?demo   … カメラなしのデモ（手のかわりに画面中央）
# http://localhost:8080/?debug  … 手の検出点を表示
```

カメラとマイクは HTTPS か `localhost` でのみ使えます。

## ライセンス

- three.js — MIT（`vendor/three/LICENSE`）
- MediaPipe Tasks Vision と手の検出モデル — Apache 2.0（`vendor/mediapipe/LICENSE`）
