import sys,io
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8"); sys.dont_write_bytecode=True
sys.path.insert(0,sys.argv[1]); import villa
d=villa.load(); N="天城高原別荘地"
def go(t,h=""):
    r=villa.judge(d,machi="伊豆市",location="伊豆市冷川",headline=h,**({"comment":t} if "comment" in villa.judge.__kwdefaults__ else {"description":t})); return villa.level(d,{"machi":"伊豆市",**r})
pos=["自然豊かなNに建つ戸建◆施工","N内に所在する2LDKの戸建です。","N内に所在する木立の中のログハウスです。","眺望良好。N内の閑静な別荘地です。","〇「N内」 〇3台以上","「N内」","閑静なN内の中古戸建","N内の別荘地です"]
neg=["近隣物件 N内の中古戸建","姉妹物件はこちら 自然豊かなNに建つ戸建","N内に所在する管理事務所まで車5分","N内に所在する弊社モデルハウス","N内の閑静な別荘地に隣接する土地","N内の別荘地ではありません","N内の別荘地まで車5分","N内の別荘地を望む高台","N内の友人の別荘地です","Nの隣の閑静な別荘地です","近隣の「N内」","「N内」から車5分","「N内」のレストランまで徒歩5分","徒歩圏〇「N内」","〇「N外」","〇「N」","〇「N内」〇弊社にて買取","自然豊かなNまで車5分","自然豊かなNを望む戸建","自然豊かなN","人気のN♪四季折々","弊社はNに所在する戸建を多数扱います","N内に所在するゴルフ場近くの戸建","ここは自然豊かなN内の別荘地に似た土地","N内月極駐車場オーナーチェンジ","別荘にも最適","別荘地内の物件です","N内に所在する店舗まで3km。中古戸建","隣はN内の閑静な別荘地です。","周辺はN内の別荘地です","N内の温泉施設が使える別荘地です。","現地は、N内の別荘地の手前です。","〇「N内」 〇の管理棟","N内の戸建をお探しの方へ。N内の別荘地です","近隣情報：〇「N内」","最寄り施設\n〇「N内」","成約済み\nN内に所在する戸建"]
for t in pos: print("肯定",go(t.replace("N",N)),t)
for t in neg:
    r=go(t.replace("N",N)); print("★誤" if r=="確定" else "  否",r,t)
print("見出し");
for t in ["閑静なN内の中古戸建","自然豊かなNで過ごす","N内の別荘地です。","「N内」"]: print(go("",t.replace("N",N)),t)
