"""Build the demo recording (demo/demo_session.mp4) and transcripts (demo/*.json, *.vtt).

The dialogue is invented for testing the UI only. Requires ffmpeg with libass.
Usage: python scripts/build_demo_media.py
"""
import json
import random
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo"
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

D = [
    ("co", "こんにちは。今日はお時間をとっていただいてありがとうございます。どんなことでお話ししたいか、まずは自由に聞かせてください。"),
    ("cl", "はい、よろしくお願いします。えっと、今年の春に部署異動があって、新しいチームに入ったんですけど、そこからずっと疲れが取れない感じがしていて。最近は日曜の夜になると、もう次の日のことを考えて気持ちが重くなってしまうんです。"),
    ("co", "春からずっと疲れが続いていて、日曜の夜には翌日のことで気持ちが重くなる。"),
    ("cl", "そうですね。前の部署では、そこまでじゃなかったんですけど。"),
    ("co", "新しいチームでの毎日が、どんなふうにしんどいのか、もう少し教えていただけますか。"),
    ("cl", "仕事の量も増えたんですけど、一番は上司との関係かもしれません。指示がその日によって変わることが多くて、言われたとおりにやったのに、あとから違うと言われたりして。何をどうすればいいのか、わからなくなるときがあります。"),
    ("co", "言われたとおりにしたのに、あとから違うと言われる。それは戸惑いますよね。"),
    ("cl", "はい。最初は自分の理解が足りないんだと思って、メモを取ったり確認したりしてたんですけど、それでも変わらなくて。"),
    ("co", "ご自分なりに工夫をされてきたんですね。メモを取ったり、確認したり。"),
    ("cl", "一応は。でも、確認しすぎると今度は「それくらい自分で考えて」と言われてしまって。どっちにしても怒られる気がして、最近は話しかけるのも少し怖いです。"),
    ("co", "確認しても、しなくても、うまくいかない感じがある。それで話しかけること自体が怖くなってきた。"),
    ("cl", "そうなんです。自分が悪いのかなとも思うんですけど。"),
    ("co", "自分が悪いのかな、と思うこともあるんですね。そう思うのは、どんなときが多いですか。"),
    ("cl", "同じチームの人は、わりと普通に上司とやりとりしているように見えるんですよ。だから、うまくいかないのは私だけなのかなって。会議のあととか、一人で反省会みたいになってしまって。"),
    ("co", "周りの人と比べて、自分だけがうまくいっていないように感じる。会議のあとに一人で振り返ってしまう。"),
    ("cl", "はい。家に帰ってからも、あのときこう言えばよかったとか、ずっと考えてしまいます。"),
    ("co", "家に帰ってからも頭から離れないと、休まる時間が少ないですね。眠れていますか。"),
    ("cl", "寝つきは悪くなりました。布団に入ってもいろいろ考えちゃって、一時間くらい眠れないこともあります。朝も、目覚ましの前に目が覚めてしまったり。"),
    ("co", "寝つきが悪くなって、朝も早く目が覚めてしまう。体のほうにも、だいぶ疲れが出ているようですね。"),
    ("cl", "そうかもしれないです。休みの日も、前は友達と出かけたりしてたんですけど、最近は家でぼーっとしてることが多いです。"),
    ("co", "前は楽しめていたことにも、気持ちが向きにくくなっている。"),
    ("cl", "そうですね。出かけても、結局仕事のことを考えちゃうので、それなら家にいたほうがいいかなって。"),
    ("co", "今のお話を聞いていて、ずいぶん長いあいだ一人で抱えてこられたように感じました。このことを、誰かに話したことはありますか。"),
    ("cl", "あまりないです。同期の友達に少し愚痴を言ったくらいで。家族には、心配させたくないので、言ってないです。"),
    ("co", "ご家族には心配をかけたくない、という気持ちがあるんですね。"),
    ("cl", "はい。パートナーも最近仕事が忙しそうなので、私の話で疲れさせたくないなと思って。"),
    ("co", "相手を気づかって、話さないようにしている。その分、ご自分の中にたまっていくものもありそうです。"),
    ("cl", "それは、あると思います。正直、ときどき全部いやになって、転職したほうがいいのかなと考えることもあります。"),
    ("co", "転職、という考えも浮かんでいるんですね。どのくらい前から考えるようになりましたか。"),
    ("cl", "夏ごろからですかね。求人サイトを見たりはしてます。でも、まだ一年もたってないのに辞めるのは逃げなのかなとも思って。"),
    ("co", "辞めたい気持ちと、ここで辞めたら逃げになるんじゃないかという気持ちの、両方があるんですね。"),
    ("cl", "そうなんです。どっちが本当の気持ちなのか、自分でもよくわからなくて。"),
    ("co", "どちらも本当の気持ちなのかもしれませんね。逃げになる、というのは、どなたかにそう言われたことがあるんですか。"),
    ("cl", "直接言われたわけじゃないんですけど、親がわりと、一度始めたことは最後までやりなさいというタイプで。小さいころから、そう言われて育ったので。"),
    ("co", "一度始めたことは最後まで、というご家庭の考えが、今の迷いにも関わっているのかもしれない。"),
    ("cl", "そうかもしれないです。今まであまり意識したことなかったですけど、言われてみると、そうかもしれません。"),
    ("co", "少し立ち止まって考えるきっかけになったようですね。今、どんなことを感じていますか。"),
    ("cl", "なんか、ちょっとほっとしたというか。自分が弱いからだと思ってたんですけど、それだけじゃないのかなって。"),
    ("co", "自分が弱いからだけではないかもしれない、と思えたんですね。"),
    ("cl", "はい。でも、だからといって、どうしたらいいのかはまだわからないです。"),
    ("co", "すぐに答えを出さなくても大丈夫ですよ。まずは、今の状況を少し整理してみませんか。今の職場で、これは続けてもいいと思える部分はありますか。"),
    ("cl", "仕事の内容自体は、嫌いじゃないんです。前の部署より専門的なことができるので、それは面白いと思います。"),
    ("co", "仕事の中身には面白さを感じている。しんどさの中心は、上司とのやりとりのほうにありそうですね。"),
    ("cl", "そうですね。上司とのことさえなければ、たぶん辞めたいとまでは思わないと思います。"),
    ("co", "大事なところが見えてきた気がします。上司とのやりとりについて、社内で相談できる人や窓口はありますか。"),
    ("cl", "人事の面談が年に一回あるんですけど、来月がちょうどその時期です。でも、そこで上司のことを言っていいのか、迷っていて。"),
    ("co", "来月の面談で話すかどうか、迷っているんですね。どんなことが気がかりですか。"),
    ("cl", "上司に伝わったら、もっと関係が悪くなるんじゃないかと思って。評価にも響きそうですし。"),
    ("co", "話したことが上司に伝わって、かえって状況が悪くなるのが心配。それはもっともな心配だと思います。"),
    ("cl", "はい。なので、結局何も言わないで終わっちゃいそうな気がします。"),
    ("co", "面談で何を話すか、何は話さないでおくか、次回までに一緒に考えていくこともできます。どうでしょう。"),
    ("cl", "それは、助かります。一人で考えると、どうしても悪いほうにばかり考えちゃうので。"),
    ("co", "では、それを次回の一つのテーマにしましょう。それから、眠りのことも気になっています。この一週間、寝る前の時間をどう過ごしているか、少し気にとめてみてもらえますか。"),
    ("cl", "わかりました。寝る前はたいていスマホを見てるので、それも関係あるかもしれないです。"),
    ("co", "ご自分でも思い当たることがあるんですね。無理に変えなくていいので、まずは気づいたことを覚えておいてください。"),
    ("cl", "はい、やってみます。"),
    ("co", "今日はいろいろなことを話してくださいました。話してみて、いかがでしたか。"),
    ("cl", "最初は緊張してたんですけど、話してるうちに、少し頭の中が整理された気がします。親のことは、自分でも意外でした。"),
    ("co", "ご自分でも意外な発見があったんですね。今日はここまでにして、また来週、続きをお話ししましょう。"),
    ("cl", "はい。ありがとうございました。"),
]

CO_NAME, CL_NAME = "カウンセラー（デモ）", "相談者デモ"


def build():
    random.seed(7)
    t = 2.0
    segs = []
    for sp, text in D:
        rate = 3.6 if sp == "cl" else 4.0  # slowed down so the demo is ~15 min
        dur = max(1.2, len(text) / rate)
        start, end = t, t + dur
        # long client turns: split into two ASR-like segments; the counselor nods in between
        if sp == "cl" and len(text) > 70:
            cut = text.find("。", len(text) // 3)
            if 0 < cut < len(text) - 5:
                a, b = text[:cut + 1], text[cut + 1:]
                mid = start + dur * len(a) / len(text)
                segs.append({"speaker": "client", "start": round(start, 2), "end": round(mid, 2), "text": a})
                segs.append({"speaker": "counselor", "start": round(mid - 0.3, 2), "end": round(mid + 0.3, 2), "text": "うん"})
                segs.append({"speaker": "client", "start": round(mid + 0.4, 2), "end": round(end + 0.4, 2), "text": b})
                end += 0.4
            else:
                segs.append({"speaker": "client", "start": round(start, 2), "end": round(end, 2), "text": text})
        else:
            segs.append({"speaker": "client" if sp == "cl" else "counselor", "start": round(start, 2),
                         "end": round(end, 2), "text": text})
        t = end + random.uniform(1.2, 3.5) + (random.uniform(1, 4) if sp == "co" and "？" in text else 0)
    total = t + 3
    return segs, total


def write_vtt(segs, path):
    def ts(x):
        h, r = divmod(x, 3600)
        m, s = divmod(r, 60)
        return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"
    lines = ["WEBVTT", ""]
    for i, s in enumerate(segs, 1):
        name = CO_NAME if s["speaker"] == "counselor" else CL_NAME
        lines += [str(i), f"{ts(s['start'])} --> {ts(s['end'])}", f"{name}: {s['text']}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_ass(segs, path):
    def ts(x):
        h, r = divmod(x, 3600)
        m, s = divmod(r, 60)
        return f"{int(h)}:{int(m):02d}:{s:05.2f}"
    head = """[Script Info]
ScriptType: v4.00+
PlayResX: 640
PlayResY: 360
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CO,Noto Sans CJK JP,17,&H00F7E3C9,&H000000FF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,3,6,0,2,24,24,16,1
Style: CL,Noto Sans CJK JP,17,&H00D2E6F5,&H000000FF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,3,6,0,2,24,24,16,1
Style: HL,Noto Sans CJK JP,14,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    for s in segs:
        if s["text"] in ("うん",):
            continue
        st = "CO" if s["speaker"] == "counselor" else "CL"
        who = "カウンセラー" if st == "CO" else "クライエント"
        ev.append(f"Dialogue: 0,{ts(s['start'])},{ts(s['end'])},{st},,0,0,0,,{{\\b1}}{who}{{\\b0}}　{s['text']}")
        # speaking indicator over the tile
        x = 34 if st == "CO" else 334
        ev.append(f"Dialogue: 1,{ts(s['start'])},{ts(s['end'])},HL,,0,0,0,,{{\\pos({x},44)}}● 発話中")
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    segs, total = build()
    (OUT / "demo_transcript.json").write_text(json.dumps({"utterances": segs}, ensure_ascii=False, indent=1), encoding="utf-8")
    write_vtt(segs, OUT / "demo_transcript_zoom.vtt")
    ass = OUT / "_demo.ass"
    write_ass(segs, ass)
    vf = ("drawbox=x=24:y=36:w=282:h=190:color=0x2c3e57:t=fill,drawbox=x=324:y=36:w=292:h=190:color=0x4a3b30:t=fill,"
          f"drawtext=fontfile={FONT}:text='カウンセラー':x=130:y=126:fontsize=20:fontcolor=white,"
          f"drawtext=fontfile={FONT}:text='クライエント役':x=405:y=126:fontsize=20:fontcolor=white,"
          f"drawtext=fontfile={FONT}:text='DEMO  %{{pts\\:hms}}':x=24:y=10:fontsize=14:fontcolor=0xaab4c3,"
          f"subtitles={ass}")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "lavfi", "-i", f"color=c=0x141b26:s=640x360:r=4:d={total:.1f}",
           "-f", "lavfi", "-i", f"anullsrc=r=16000:cl=mono",
           "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-g", "8", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "16k", "-shortest", "-movflags", "+faststart", str(OUT / "demo_session.mp4")]
    subprocess.run(cmd, check=True)
    ass.unlink()
    print(f"{len(segs)} segments, {total / 60:.1f} min")


if __name__ == "__main__":
    main()
