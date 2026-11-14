#!/usr/bin/env python3
"""Fase 2: descarga de la AEAT las tablas del IRPF por tramos de rendimiento para cada CCAA, 2011-2024.

Uso:   python3 descargar_aeat_irpf.py        (en Windows: py descargar_aeat_irpf.py)
Solo biblioteca estándar. Crea irpf_ccaa/ junto al script, se salta lo ya descargado, espera 1 s entre
peticiones (son unas 1.000: unos 20 minutos) y al final crea irpf_ccaa.zip para enviármelo.
Si se corta, vuelve a lanzarlo: continúa donde lo dejó.

Para cada ejercicio y comunidad (más el total nacional) abre su "Mapa web" y baja las tablas por tramos de:
base imponible del ahorro, base imponible general, ganancias patrimoniales del ahorro y rendimientos del
capital mobiliario del ahorro. Cada tabla trae, por tramo (incluido "Mayor de 601" miles de euros), el número
de declaraciones y el importe. Las direcciones de los mapas salen de lo que descargó la fase 1.
"""
import pathlib
import re
import html as H
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE = "https://sede.agenciatributaria.gob.es/AEAT/Contenidos_Comunes/La_Agencia_Tributaria/Estadisticas/Publicaciones/sites/irpf/"
RAIZ = pathlib.Path(__file__).resolve().parent / "irpf_ccaa"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"}
MAPAS = {  # ejercicio -> {CCAA: mapa web de esa CCAA}
    2011: {"AND": "2011/mapa18657ad5018628a3e8675a69f8a4735da960326d.html", "ARA": "2011/mapa55ae7fdc9b41d81c374d37636beca163b0951fda.html", "AST": "2011/mapa72cb41b41cedfc0a29b80a6d4ffef3e0e30c1e7e.html", "BAL": "2011/mapa592b6824cc76b97299f8c848d49f4a3d369a597c.html", "CAN": "2011/mapa1cadb4f057ee62602ac4a7a437a2496f38bec886.html", "CAT": "2011/mapa3ea663300427e919c73a63f645b91ad91614ca87.html", "CLM": "2011/mapaf5d22d825306594a721614db12d90767fbf58b90f.html", "CNT": "2011/mapa34d388aca7d90603230e97867736b98d75a1da36.html", "CYL": "2011/mapa298a15d2a5b802daffdd5b7021781278121e1ed1.html", "EXT": "2011/mapa2970cb267e996663190288e6dc2ba11341a92cca.html", "GAL": "2011/mapaf6a069ff31843bab794bab09cfcfdcba5ce5c998a.html", "MAD": "2011/mapaf4c9f2e31768c40b3f04101173631bf554c06099d.html", "MUR": "2011/mapafef05396a43ddf28bbcf3f8c017de97804413d1b.html", "RIO": "2011/mapaf2e2d186bcc4a66d388e0fd024c8db631d3dcc72f.html", "TOT": "2011/mapaf9b3d6f227be4e7710da162622a82bdde0a4d6f2.html", "VAL": "2011/mapaf1a114a47ce9b378c9b40595a7dcdae7d4ee7d2da.html"},
    2012: {"AND": "2012/mapaf28e1da00ca9959d8bd00dec1b4616acf1e08dbc1.html", "ARA": "2012/mapa429df0e02e76c0a832ebd95aa24a3ade54f5449d.html", "AST": "2012/mapaf45a261d021f0354a1a7e5950048c009858d26738.html", "BAL": "2012/mapa61be9d63c3e3ca8f872467cb01f6ae2baa71d06c.html", "CAN": "2012/mapaf1ae10d9c40eed50eed7e4a1fe9f4f2b897c6e70.html", "CAT": "2012/mapa5691f82cb9f1522dbd7d419983cb3a73b09ae18c.html", "CLM": "2012/mapa657ed904228be166a80afd06809f904c02e87f15.html", "CNT": "2012/mapa46befbbb2b44400143de1ff038ad3e32b7586cf5.html", "CYL": "2012/mapaf2410eafda6fc9b6d41e1476ead552f7cc470e082.html", "EXT": "2012/mapa51f1621f0056bc196a846b7a121efee6f4673b76.html", "GAL": "2012/mapa748005e1d730eb27eb4e8f6ea61b401043b631c7.html", "MAD": "2012/mapaf3a11dbd3e163a413882d08a7fa0ad97d0f88ebcd.html", "MUR": "2012/mapaf3f80aadf7fc54f7777c8cb2cf56f30e41e2e2ce8.html", "RIO": "2012/mapaf2f9bd0e893adc7acabe2822248a7ac9cc2e09158.html", "TOT": "2012/mapa2b44d9a057eacfc06b7a74b83279b003c967ad3b.html", "VAL": "2012/mapaf8f60ead87c6728434a0d6de3f2bf10916d8b963.html"},
    2013: {"AND": "2013/mapaf12100cfaff6a354a8195ecb66ccf8ea125c01bf0.html", "ARA": "2013/mapa6b80d8920e1241f2b301b9c1b0ed89cb15617fe1.html", "AST": "2013/mapaf297281ddf59a42a1a17219665eea48daaa0be182.html", "BAL": "2013/mapa40121937b21a64b74b3b3086597bd802513186b2.html", "CAN": "2013/mapaf2ab3f1bf3d5bfcadfd52c787d2c3c9a60b4fc92f.html", "CAT": "2013/mapaf66a75aaf2fd33b5fd7263e87761c9477f9686a41.html", "CLM": "2013/mapa4b457596877050c7395252d72b3486096ef4ff3.html", "CNT": "2013/mapa5d81efafaaf30c6c1d0f923a50210421f09e3081.html", "CYL": "2013/mapaf40dd0858713f256c00160e3029840fbad2491658.html", "EXT": "2013/mapaf78a9668ba2afa729ddf3896d9e21aaff74716c9f.html", "GAL": "2013/mapaf251a1cfc5ddecd4eb1730d2092d51de5d707df55.html", "MAD": "2013/mapaf5de2b6694088121b6bd28e9832ac9f6fb03904ab.html", "MUR": "2013/mapa85b381e4056e9258680466f451ab7cbd21aeac3.html", "RIO": "2013/mapa7912301f8f431fbebf36841aa8ff77c339661b55.html", "TOT": "2013/mapaf305e93fee4fb2056125311da3180c8c585e61589.html", "VAL": "2013/mapa56088ad1eecad4e2a8ac4ebdcedd996cdc6c163c.html"},
    2014: {"AND": "2014/mapa12fac1835b9c7b503ca763e9ff1c77e363bd56f5.html", "ARA": "2014/mapa5cb2dd56b57877929c32bcaddd3a2ea8bfa4a9a4.html", "AST": "2014/mapaf5b90fd6bdf6498b0924030fb449e8fe2ffc62d2a.html", "BAL": "2014/mapa1e5401784247d4e2a78e1cc0566887ff6703fdda.html", "CAN": "2014/mapacd28140de13fd3d64a254dd89feac1e13eef3dd.html", "CAT": "2014/mapaf1c03ea96ea472448b51d5fe6d5a4831d977a9900.html", "CLM": "2014/mapaf2034dfadb84b2fe08b47cf4b28c978686cc2500c.html", "CNT": "2014/mapa662d643c56526efc26f5e827ac8a0af2ee5f7d27.html", "CYL": "2014/mapa1c8a8a9531f99fb2d7bbb1ce3d0d737d9d946b06.html", "EXT": "2014/mapa759c33dc4b4f47246fd3acd2a8126585d58cb16.html", "GAL": "2014/mapa3b82af85a9f71e2bed71f5dab29db4fdcd79b3d5.html", "MAD": "2014/mapa620264837854d62122bf69e48a99d88044391103.html", "MUR": "2014/mapaf1b25d60ce9c02470551a12f5d0bf9f8afb6572fd.html", "RIO": "2014/mapaf6e24dcf0271d649ac20d2aabc3e97f65890dfcce.html", "TOT": "2014/mapa49d0e41b13111444286c9400a2e82c05d46ea8a0.html", "VAL": "2014/mapaf7f76b5d9525eb665990f00aac5cc327165c0d363.html"},
    2015: {"AND": "2015/mapaf5fe8408ef4c2cd9cc493ba9d8c9871e4fef713.html", "ARA": "2015/mapaf57163f3ee7682294c1442299cee592f5272bd6.html", "AST": "2015/mapa350bb821b20b1275cf3c9376138f1a7f81200b39.html", "BAL": "2015/mapa630b2cba1cad6de5cf9769bdbaee7a01145ab8b3.html", "CAN": "2015/mapa15595565af8fbd1d24e07c6bf595e649dc9b7ed9.html", "CAT": "2015/mapaf2a5bfe80eb5f71521fd852ea629cf6b690daee22.html", "CLM": "2015/mapa34602b2c423a83c0a916eaa5fb80cc51d66ce464.html", "CNT": "2015/mapaf2fe39ea502dd25e517502cd2d90d9ae88b13535.html", "CYL": "2015/mapaf28f38a5853b5557d47d07517f1bfc4379d5c6174.html", "EXT": "2015/mapaf23b52f6327b9946e25dbf8d5a7990992c9de44c6.html", "GAL": "2015/mapa309543bff526af445d45751d42580763905648ce.html", "MAD": "2015/mapaf1bfb3b832c0d343d39924bc9bf87eec93c21e831.html", "MUR": "2015/mapaf29a4d9d546a5a1a4b85c84795d975f8bdee349cb.html", "RIO": "2015/mapaf24291104d83e09062cf6e65a7e0ea98dfb933948.html", "TOT": "2015/mapa5d2024c7e29b903ed6758e0f7d8a1221591e0290.html", "VAL": "2015/mapaf2b8b2959b4114ac90bd007c2f27328665c2f4dcb.html"},
    2016: {"AND": "2016/mapa1ffb17638c6f6808fb918bbc46200512489af83c.html", "ARA": "2016/mapa2b62a07dd35653787dae4423969cbf160734b7fb.html", "AST": "2016/mapaf14b4f2e3fddd393d4ba4b96dabc3579eb185d33e.html", "BAL": "2016/mapa79c2e653a93a03d6fe5bd7fcce084f038e5ec9cc.html", "CAN": "2016/mapaf177835e5b1dcdef80a9bca74354d0b2f12609ffd.html", "CAT": "2016/mapaf1c986e0a705e304586198a95adc48569085956c7.html", "CLM": "2016/mapa279eb3f6ebd24379c3a227ddc5042b5c4d0336c3.html", "CNT": "2016/mapa105b21adab0da673fc56db83211ac0efc8459ccf.html", "CYL": "2016/mapa5b9cb7f66a80628c6c8abeed064b12f9ebbed79.html", "EXT": "2016/mapafaf06b22ac567ff37c8754a7fcc4ece01880b2d1.html", "GAL": "2016/mapaf5c14711e6ae696f9c806a7e7c9b095b0fba26d3b.html", "MAD": "2016/mapaf4813a8b9901eb54b97125795b1197be788ae5794.html", "MUR": "2016/mapa342b0db51ddafe1feeab5b560a830cb689d12dd5.html", "RIO": "2016/mapa10006e35711ad82f3baaf70249abf97c1f19e5dd.html", "TOT": "2016/mapaf47ded7c0b0d363f8ca4589053ab191722025cd6a.html", "VAL": "2016/mapaf1efc0351eac65d42bd3e9f8c9a3c42b41bd2ae7f.html"},
    2017: {"AND": "2017/mapaf7d982bfae598d0b3fb7612bb34e7a3652bd988a2.html", "ARA": "2017/mapa3b4736d32f060e2d9b0244f127f992b19fc23431.html", "AST": "2017/mapa72746e4dbdc81260392e8a277132bc4b5cc2acd6.html", "BAL": "2017/mapa43e8c0cf7f4ee228d6365f939b4ac4f67eb3f723.html", "CAN": "2017/mapaf3c8706792dd3628cc7a5010ac3ba0cd42aaaa211.html", "CAT": "2017/mapa62378e242e3102fcd0d14be9f6c0aa3ff128a274.html", "CLM": "2017/mapaf1f395e1e57a278333a4e54d2aca02940379bf410.html", "CNT": "2017/mapaf6f18de8593783f869f2a45c7fee88b4650105542.html", "CYL": "2017/mapaf5d50d7edcbf5f07129440a58f893d9d042547a3d.html", "EXT": "2017/mapaf7710dcb33a51e9cc96da52f171a3cc1afd92b440.html", "GAL": "2017/mapaf6ebde1ce9be293706f551fd24b6890e1619ddaee.html", "MAD": "2017/mapa41724538240060502fc9d6e0deecab14981610a4.html", "MUR": "2017/mapa14270763597cef78cd1f280905db741c2814c54a.html", "RIO": "2017/mapa61ca72b7ffdbb2c0de30e1f6990fde8c84cd0c8b.html", "TOT": "2017/mapaf11b43b54f1324354139cd2d9024837b3d27e9502.html", "VAL": "2017/mapa6ad82c90aa48f87c51bcefcb6fe6a31eebe62ef4.html"},
    2018: {"AND": "2018/mapaf317cc7d98d281abdf04fa591b6d6b3319fa00f55.html", "ARA": "2018/mapaf3f6d04405722c90213ecb29ddc8dba25278d77f8.html", "AST": "2018/mapaf488566f14aefdda8cfc249c9d73c40e7fc90317d.html", "BAL": "2018/mapa6511e573473f4ce3e703b93a2f71e598e7b498ea.html", "CAN": "2018/mapa13bc038d98893d82184e9785aa419d22535f56c1.html", "CAT": "2018/mapaf7d955cf557504120b7b12d58a6aa49eb08beb35a.html", "CLM": "2018/mapaf49821039d7f29b0f09a339e6701ac8e33e8dec2e.html", "CNT": "2018/mapaf7174c7c475e13f8bc36b1871dc3749e2ea780a93.html", "CYL": "2018/mapaf167584a86e1fd10283a9cdf7d5d210d7b485dbca.html", "EXT": "2018/mapa610b9a3653a692fc88e6e4fa170087ee8a1731bf.html", "GAL": "2018/mapa25ef14a848e0fc9d686e061a498b04b5ddb0fc42.html", "MAD": "2018/mapaf643f2c83514d623e4033565000e4400a253b3836.html", "MUR": "2018/mapa249119c4a00b90f99241778511572c07427c67b0.html", "RIO": "2018/mapa27df2ac14dcb2d1a7c55a4e3ddebf93b4634202a.html", "TOT": "2018/mapaf602f189f61f0a9b4f9f57e64e8d5bca6de817f16.html", "VAL": "2018/mapa26f4c99e78a7561919c9a2af681c78d0c1434c3.html"},
    2019: {"AND": "2019/mapa6f3e2018155dd76b669c2a0d9b29769fc7b2b0c.html", "ARA": "2019/mapaf253ca6b0f18f5e7af74cefc017d501795c13bb38.html", "AST": "2019/mapaf2cef668686f8e3938827d883335afbe6246a3f25.html", "BAL": "2019/mapa7f23f984c74f7d60cf88389af8a0a0bc7b0c3483.html", "CAN": "2019/mapaf63ec18692aa5415d1da8c3c11c2fb15cecf72b8c.html", "CAT": "2019/mapaf200823392c70835e7dce171cbea2f5c3ad292ace.html", "CLM": "2019/mapaf56d2185ad509d9e3d0153ce4bc613255bf574a67.html", "CNT": "2019/mapaf7d77386a0c51c8ce3c6ca31cbb445de77a45d22b.html", "CYL": "2019/mapade54e383b579e8eec7ef57dd6c2249ec76ca30a.html", "EXT": "2019/mapaf4e78d0d1c4ea452553d5f1f61e67188f1530f5.html", "GAL": "2019/mapaf66a4ed1b647ebc83d1275935db8797f863a5bc52.html", "MAD": "2019/mapaf4ad2db8aa7e7be2ad0a1baab736c36aa07d6b67.html", "MUR": "2019/mapaf3c48e7d0c55758e749f1682626487835c5f81a1b.html", "RIO": "2019/mapa7568171054f6d9e88b4c1eb6c141663acf870bde.html", "TOT": "2019/mapaf68114c17a40d7a232d67787bd55d814b06b674b2.html", "VAL": "2019/mapa267802f8acb1a1738c3f4dfde95ee83a89d9fd3a.html"},
    2020: {"AND": "2020/mapaf6e1de77f00b0dc4d42ccad3c3bb24488290f6eaa.html", "ARA": "2020/mapaf7afa9e557c8e6d728993c155162bd767598bc55.html", "AST": "2020/mapa6f4a5c64a1fcc14b5d18c7188affa49334152f0e.html", "BAL": "2020/mapaf67197d9e967bf27d9bf91cb7033557fcd1176569.html", "CAN": "2020/mapaf6b24ff5d877f877a34d526786136bc7b28dec84f.html", "CAT": "2020/mapa1665865e8613195951b34d182cdcd67365c2d313.html", "CLM": "2020/mapa6a9cfcb980c9a6da73dc16f3d75f7655115f5f55.html", "CNT": "2020/mapa11eb57d851d9b5a2fd6d56a9ba2f52217523e855.html", "CYL": "2020/mapaf2a3630b00fb4f9d3405ed6a78fa7f8380fce26fd.html", "EXT": "2020/mapaf110d456c2f9bd259bbe67780c212d4205dccc991.html", "GAL": "2020/mapa7981eaf51bf4ac6d6378daafb9cab071c4e80b84.html", "MAD": "2020/mapa3fc3ab9834dff5fcf1fceb6ddc23613bc2f3e27e.html", "MUR": "2020/mapaf5c7f95fadb2980bf100a1efdfe61d871eafc9e3d.html", "RIO": "2020/mapa6ed0aa165c56be339c6b16839b8f3f4e67fca1a.html", "TOT": "2020/mapa3611577d7713901bc32df86e9e21bb822ee7d12c.html", "VAL": "2020/mapaf23fa9d5bf6fd52641f4e982713054a1216c4c221.html"},
    2021: {"AND": "2021/mapa2fb35f2f7207a78b1dddb9ee5c04156eace65fdd.html", "ARA": "2021/mapaf352b5c5ef7c14d610418549ebd2589b4c2ef3d1f.html", "AST": "2021/mapa2bba7f3536c723df91a75afbd192664ba4a5a247.html", "BAL": "2021/mapa76a175ef58980dd374ecb35e4938d2dfb4f41b01.html", "CAN": "2021/mapa391ec9a55bbc55fc4f9784971953e72bee278914.html", "CAT": "2021/mapa676fe87822d4d7066ddf876e8e93f382f57b6c97.html", "CLM": "2021/mapaf657b36920a2b32ee5ec084fb994bfc02320f74ce.html", "CNT": "2021/mapaf404895b46e97ef31746cd9e7c73eef8de86e3412.html", "CYL": "2021/mapafbf416214ccbc8eb48561bda4833ee169a3341d3.html", "EXT": "2021/mapa6d14f260fd1c569592518b5817b6f79a7ca4f9b3.html", "GAL": "2021/mapaf71b51e79437fdcdab41fcd002e61ee724e5467a2.html", "MAD": "2021/mapaf4f5bea7e50455ee5aee4bacbd445d3b3e1b1f516.html", "MUR": "2021/mapa5a279314d6f8ff27652955bb56699476515135ce.html", "RIO": "2021/mapaf6dbf4d8ad8837b7b0e66b87af87a51826e81a279.html", "TOT": "2021/mapaf59605b23be445b5d98d7e7eb90efc849681c08fc.html", "VAL": "2021/mapa33e5107be3ebd1379e6fa26a5a0c98b2dab7b009.html"},
    2022: {"AND": "2022/mapa51a3b5b575e0ecf33479c980c0ec640324f599d2.html", "ARA": "2022/mapa5aa445d3abb1199a4f053bfae4a9be130de8f8d5.html", "AST": "2022/mapaf74c60aa354a56569b842c06e52c1273cc2487ea5.html", "BAL": "2022/mapaf678929f56cfac834900a3f6860c1f68565e7c9ed.html", "CAN": "2022/mapaf1fe1aae7550e87860a49fef9fa638498d414a934.html", "CAT": "2022/mapa23778a21f66c2a4689876531b5db07b40c2f89d2.html", "CLM": "2022/mapaf33a6e02791b68d69c421aa5397ced497f1938086.html", "CNT": "2022/mapaf7c14a0be63118ff9d5ea8c875426bcc2f4d109f1.html", "CYL": "2022/mapa5a278225eca80281b388ac064da439b6c454adb1.html", "EXT": "2022/mapaf45bbd79b8eeb5069a2f4432e57be303d80f2d3b5.html", "GAL": "2022/mapa4e0e68c8dddcc641ca51a3e6bd85dc63253f1c94.html", "MAD": "2022/mapaf61f220015c0300e0705beedb4cb187dfc0d6861b.html", "MUR": "2022/mapaf245e228274fda2afd3529b9c0fbb266f3e0dc6e1.html", "RIO": "2022/mapa11095f5d8a317812e626147489f92ca0f9e7327a.html", "TOT": "2022/mapa20d56cbb430bd87941c5552650ffbd8ca2253374.html", "VAL": "2022/mapaf202bde9e768565b7996840d40fcbe768384969f2.html"},
    2023: {"AND": "2023/mapaf4cf3f79aafce0fdaab536b9f9a330bb581509c44.html", "ARA": "2023/mapaf43dc3530cc4608a45c888d1b3fa5dd8b187088b0.html", "AST": "2023/mapaf5981a0d427832e1b8f4b3c5980ff4a05f2d15b3a.html", "BAL": "2023/mapa2c3be9af4126909b45f77d33019c54e60ca405de.html", "CAN": "2023/mapaf2b57415d2c85b1b0e78ae6fbf481bdad178f70.html", "CAT": "2023/mapaf77d201137fc9778fc9cded8a010a0a3b69b44447.html", "CLM": "2023/mapa4bb6ed0474120dc744d21c6007ab673b4ea86b2e.html", "CNT": "2023/mapaf73ffccd52621dfeb1a3ab1682d6dafe059a60ecf.html", "CYL": "2023/mapa1aac53be886138b86b55784b977d02ec533d4abe.html", "EXT": "2023/mapa1f6010e41bdf9125e039cf920e22f3b0e43df8e3.html", "GAL": "2023/mapa8f16051a7224b943c3d829043030dc35f2b9826.html", "MAD": "2023/mapaf76111188f2a7fa43513494338f31db5d68bf2ffb.html", "MUR": "2023/mapa3f2e1ed91409a40b269bdd624849775787f98ae.html", "RIO": "2023/mapaf33fc816af07176dbda098df2fc9fc819798009f3.html", "TOT": "2023/mapaf2425ba5d39f8746330055bd4412ce9218dbbf20b.html", "VAL": "2023/mapa63c8d30a621a91732c25574b92eb9e2f29b31c92.html"},
    2024: {"AND": "2024/mapaf2670411db42776add64dd3da59deff3a839976e0.html", "ARA": "2024/mapaff66d7731a6dd75559b5ca17931b5f2df593b18d.html", "AST": "2024/mapa24b0a2a06aa25f7612161090443473cd5dd191dc.html", "BAL": "2024/mapa4c5396aa92dc0048b01b37e26ac375a8d0bbfa1f.html", "CAN": "2024/mapa35576e72b3024db30945cf93a8656682a406fb01.html", "CAT": "2024/mapaf2d0c80436821516045022a90ff157511b0a8a4a4.html", "CLM": "2024/mapaf46d6d4da43f35c4963cd24a24280a046f25eec49.html", "CNT": "2024/mapaf4f5218465ec72cd50f76eacba8b73520702d1114.html", "CYL": "2024/mapaf523c1098acea2353080ec88fb164909b1ff0642d.html", "EXT": "2024/mapa7a78ba5397b36dab211e831d673cff96ae7b4374.html", "GAL": "2024/mapa60d1417164977ef80fa733b97817563495f6232d.html", "MAD": "2024/mapa6dfa46a6720f789639f6314d7ac2145903417c03.html", "MUR": "2024/mapa3c8f7c618eebb8daa6217f4d18f97c19c492dfa6.html", "RIO": "2024/mapa4c3735af415a0de3b8de5a6e8a4eb2b490448d30.html", "TOT": "2024/mapaf8fc116b0b021a1b3060e5c431c5131ddbe01d69.html", "VAL": "2024/mapaf7166fa36fa4b960d602710cadf2e8c71bbf6fc69.html"},
}
TABLAS = {  # nombre -> patrón del título en el mapa (se baja cada coincidencia, como máximo 3)
    "bi_ahorro": r"^\d+\.?\s*Base imponible del ahorro$",
    "bi_general": r"^\d+\.?\s*Base imponible general$",
    "gp_ahorro": r"^\d+\.?\s*Saldo neto positivo de ganancias .*(base imponible|B\.\s*I\.?) del ahorro",
    "rcm_ahorro": r"^\d+\.?\s*(Saldo (neto positivo de los )?rendimientos .*capital mobiliario .*ahorro"
                  r"|Rendimiento neto computable del capital mobiliario a integrar en la base imponible del ahorro)",
}
log = []


def get(url):
    time.sleep(1.0)
    for intento in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", errors="ignore")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = e
            time.sleep(5)
    log.append(f"ERROR {url}: {err}")
    return None


def enlaces(html, base):
    return [(re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", t))).strip(), urllib.parse.urljoin(base, u))
            for u, t in re.findall(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', html, re.S | re.I)]


def main():
    RAIZ.mkdir(exist_ok=True)
    for anio, mapas in MAPAS.items():
        for cc, ruta in mapas.items():
            d = RAIZ / str(anio) / cc
            d.mkdir(parents=True, exist_ok=True)
            hechos = {f.stem.rsplit("_", 1)[0] for f in d.glob("*.html")}
            if all(t in hechos for t in TABLAS):
                continue
            url_mapa = BASE + ruta
            mapa = get(url_mapa)
            if not mapa:
                continue
            ls = enlaces(mapa, url_mapa)
            for nombre, pat in TABLAS.items():
                hits = [(t, u) for t, u in ls if re.search(pat, t, re.I)][:3]
                if not hits:
                    log.append(f"{anio} {cc}: sin tabla {nombre}")
                for i, (t, u) in enumerate(hits):
                    f = d / f"{nombre}_{i}.html"
                    if f.exists():
                        continue
                    h = get(u)
                    if h:
                        f.write_text(h, encoding="utf-8")
            print(f"{anio} {cc}: {len(list(d.glob('*.html')))} tablas")
    (RAIZ / "registro.txt").write_text("\n".join(log), encoding="utf-8")
    zp = RAIZ.with_suffix(".zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(RAIZ.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(RAIZ.parent))
    print(f"\nListo: {zp}  (envíamelo). Incidencias: {len(log)} (ver irpf_ccaa/registro.txt)")


if __name__ == "__main__":
    main()
