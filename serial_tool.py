"""嵌入式串口调试工具。

保留原串口工具的完整功能，并适配为 APK 工具的 ttk.Frame 页签。
"""
import base64
import marshal
import types
import zlib
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from serial.tools import list_ports


_ORIGINAL_CODE = (
    'c-ri}30xf4nJ?Pa3sf)AP1EfAzKBIE0)bWpNJ0ys0ySC??FJfX3A#~rqs3dC%s4@g9myIeLW*Y8I7$SLW8rK<juXq7%rDBkc`sd}'
    'q+;rE$G&rgY|Xp(7g@G%GXCA)yYHM+-PP4l-85M8B=hX$&~@r8-#K;8cfRwT@B5z~iQpfV=kLcGr4q?=k}e5>HA$S@U(EAY>Xd=M'
    '(kAJ4xl_Jf;Z$r7bB1jXcZR2N?{O!N{wkeH^jGCnfxogQ^>(#W?Mb6?YS7;ZX9W5i>5L@gha|13l12Xz3J{+z5+4TQGezRVL45Y&'
    '_)@tun!v%ke33j#5ML+~uLAK!BJpYvUm_B(0r9Iv>Q*=thzRhmQY23#h_4cf*Mj)9B4x>(DKU}^389OV5K)y<F4mcf;`AUcnvY9E'
    'aRv|<!^fo`${=Fb?vqG*LA#PAhh(h{i|fdccnNi89ZJuT9LlQ1JkQyOvRZd8&f!g;2EJw%`oAFVK8$ECkh3zU^9ZYP^pN(!K})aG'
    'a>B`~`mErm)jVkLXH`QMhr`@&>9(IJz*xN3?6f$oLzWRa$iC+8FJD4Gs=Pm{!H-YjkG1fJ68yM#&UMc<e*d)>N8r=^SAQ;i`u;aO'
    'PjG1OHj_s@k81GPHf-*(aL+7O_N1(=WDSdz_Xyi1^-hS3ATWa|aY*9C2#HhLmFASiO6;I(2`o-Bh&kniG*04F5Hb*k5pocQ6ABRG'
    'L>LH_L^udlL@a@$)M`Qro;8FDgb_p>p+T{cL<D%&5|JR(fmkhyje?)rsVAa97!5zM(?CRnForNVV~rAL9H9o?9nUJaS_hpLvfbR>'
    'BNsFQ{+3B3_{TrS;GFKz+4xr-={C&!yF_A?*rfdEgHJNQC%(*1FPD(CYQ)A4ff3SbPq`pp_zLskE6k@9$!7>Q#z7vnUoU8UJO(^P'
    '@J}-E6zP5H!oZW(uZMK}lN>xn`8XJO((`@3+7>P0Yi=zFI+rBi!-hAvPhza%n0au-!b&~^qjdGw`~MsKQxL=AHoFtd8~YI!A2M5Q'
    'CiCzxiyyI^G!0rEPFCqOcboc1^N@vAIZrrEeQ12JQZO4;TkQ5hi`iy0ldRS};<TH%>1jF!A|f0E_Twgp#ny`+^*v^X1wJ~gPU|rX'
    'ic_{ZNvo|NW>-5bX0m6%gyyw&$m|5ahwU(}-R5AUdPYdnVso0f7uMbrtk&eo0SG;ACwp0)X_&Me12o$#rXKr<&B;b{G2XnS+177i'
    'HSpPCCs9K1WHTQ#Ih<zFY3XHg*i;*8X%A@u9K-}70PB%EEQ5U{>~Io}0Wuc^4mgt2!9Q#?H)8-jBw$6RvNa{cCt2KNvf8XplZn;y'
    '6RN};2Nxp8qy$c++4%GqBRoOks2u!BNCAH$XA@JwAMIRP#-(R2JTp~Er>z~8(|Gb+O4_AE7Y<Ds=#(lLkvNx`eWm!-;;CLba~+IG'
    'n@dW$wEn{S?{0)o@v~_eDBo;G7W|vaKc}O=DYIF5@NfETGI~zn|00rb&1vl^?HxSfV>pz0Fv0l3y$s<8k+2<|{EJqp*faryR4y_|'
    'eG^V57|tRoTa}CBK*})DSe3{^D5;iuCxn1jO#oU&$|bNa1z-^#I)^bM)~a2cs*|6-t@_1pyA+@dnYWCzrF#wY_Rz4@C|yB)QbI1;'
    'Zc$cdloASGKP^#PtVnG#B22Wlc=6i0Qi*VHdLfGh{huf@0+vlr@V+5%K(De|E<$f|fZkCVMTN_*FhcDuX9c|`4bW?WsL&WiMcFTy'
    'iU^~q;M}EoEL1EtJ7h-LBb*)CqP5A0NYLh7F(KPKqgT*kMSvCuqCsaA-+X+LG(;K2H#(1lhU5S==#8SAs%4D7l4Ve_oOL4FZ=H}E'
    '<tthzWXoD7<orxf7!}K}k1%*e-w;*_1=y{8VXH((tJqeUh!w0G34(Q_{EJ^V0@S)jBxjsabdz2g`nXpR@kY@NJs5Le9QRic34n^)'
    'ptY<Q{ql*`3jVvL3BKFLNAca3-HIeo^XAXliVQ(3wmjBW1e%S>zS#)q$rRAj@F?gZ3YJMviXS~$0(!PCo1T(o@Q>y2=u|%*9cBz$'
    'f{yK?d;m)GX#xpy2cLeIC@o<`A(1ZVn><0^G%vevL}?;2e0>w3)IB2kGKnlAdqp{Oh};lzigCj{kd_F>4VO_?+)`x``B{>JRg)Mi'
    'hZ=?vI95J<=NtEaarxf2uFQ}Ad{Ro5f+#k8*xcJ|we?TRSb3jyaFCUQh!ZG03DQ)+-9M~<1S$jOpa04ISKgTa(YgGm=SRPO|H3N;'
    'wUbg-?y&Y+NT_~+3YX*7Ugtpjq@0928|7!iEGLG|wqBIvQ#d&1-+JYPS0*N99uj)&LqqU=t@r)C>E}O~d}{=*MR(u%+xZ`jc_{z('
    ')V-J9_!Kqe8?Vj3Fmdk}7eMH33VzH?TFu>qmQP{Edt<-);PPAZr(eGR+*i4bBXGT)fAK9qI^U4_%U9;7PS1b+JgN*vpZgJ4*$1zk'
    'n?L<M)Nl7LegEF6U(H{A`@_-K3NX~BPs926TF`0@>|<~BpJ~?bw45X?gBG*HvXN^LO8F_Ae*gNNAA`<;1e2Q})e48x?6h!g=ia|f'
    '>bxEC;rNTS>1Ce^J|1cbC;)vJ$gEMXqE7_Bb)Vhl^nNz@mQ@Z|`v(TW|4vqg{`8X;iwz`Ib(?#R^po}xTQB$moW_U^vm>3+XHo07'
    'j5wWko2L=QWgD9dr1zng;Xb4he003tZgbcN&5rv}Pf<`vN>O9BLbVyEID(v&m4VTPv`4IJm$}<Ah~C4|)pLY|pM%Bru?qBtmG5fY'
    '+RiE(ZBFtetF*vBP}RkTaip+H^YHK>7p3X}WRa#`v(wBf9p+;e?x(tbz|wQ18zm><hMG)*K{D!xo<X|<skc}K(X?%QI|=u-tcI(H'
    ')2y-bZY$`GIFsGx)wNk|!y`^p&j8Y-DSPeSlwR!})VHyCLsMJbmR*evEZ*(3adF-RHmKf1(dbv?VE3R`r)TT4bI%_A+_2rj%D1$%'
    'ZzpAlv^J0Cza3;G<6u;T)7)?BvD^Br{UfA>je>-FGIJyrgp>KGvyuAJ)Z-)v*>KW+9Q7LdVIOv~8t$#9DJl|aExF&^n`2hXaYwjE'
    '-3R_5p}LiX%$qg%lzTpnAsm8^`*Nrjn@dQ(lyD)zRe5E@_=cH;GNjtWHK!v^MKE{*g(r+<Un)6YGU2@X%;Ym}Jb}hHd=e&!O*q$e'
    'w#(IUrFp!0I@P_0pkvxbRkOGrYU3^vm)g&_PheBnsFudd@9JaD6`U;?+cBfh8x5buwWl?wG#4{3WuMP>?HSe3c-|bYKCOH~c_z=D'
    'zJ|uD7<?UtultSuw{h>r-8|~X*U|VMFPYU-nRLP$FOiX_A{ji1!jmrRuf&bVy-r?rPCBO>Zh%ZlG~NWuRlT4(Q|*eMs=T)G&5bvs'
    'XnZGww^Dd3ZQREg4^hTL?p})<JmP)+sW-j3>1GCv?_%&h6uyV<*w1uyQ5{`wOP?D&;{AMTcgC7&=R40{f7ZRXgU0tU_#p~EME6*j'
    'p2JknVfRte4IXg^=(OnA5c)y;f_5z2Wt(;~o7$*NZ8YA_;QJ|jKW#EIrasEl=N_`T!6R<xQ@e9(Z?rRw9aLj50tCr7->hVIc2hgM'
    'X}pKQ2Pk}iwhc435z02=ej0q_0UCccg!UbwdXBhB2P)nP+83X6?%A`?x_YnJ#%<FZ-EHl3+}=^mEN<Wi(na!;^SpB+V=4m;qsqH6'
    '@#prR-9Ps9Oia;&u>;3Vrgu~nx@u^=n8C{_y!>tHJK@*EZ<yV9IgM|hOHRAgbfL+0nAy}qZEB&DTRF`zuHkBA@Kg#<y}aehw()I0'
    '&AgWVX7;r6Ca66XeAfku#-5#UGNn7I(w*R)x9zpA?NhziY;W3b*3oz~gSSz58@>M^v;PTd{}b;10XKNWt#k27msA&2uG*=_8<k9b'
    '8&%&%A3Vey?4u6$xovhjei&)Zy>lv&!V@n`uY`|>Pk?45()jAnUqEWcCF=$2glbw(r>=*6kc65CX9k0(Q+WF2?koM{{ZrfAcsh-*'
    '_oa`gQ?~?2KQKNpwFjlI4q?J~obQ-upT=&WDZgbdF_%fKxRqEjwd00~PTUI*3OuTM22ZB&<ja{?^2YO~vfX$xD4&0oL*Y5DBh!O!'
    'JO@lv|7h#<b`;&{SCBhp^;9-fzMU%H4ko<ctFf+$cBZ(VDz3kSH;_dOj|alN#{>V0&I^HfCJ_<kWP#7ES`~rcLFKzwcJ9xBC(tE+'
    'M+lw#sh`+UK!${n5STzTlx9hcSZjocSScgql|d981h00{N%l%dq$QFO>DEGt<Y;Cv>Uqj#kn){iWj0EKrEiw*1l_BYq=M3irORrk'
    'f(Yx33VvMTZGlEYgqO?wgzxB}r;4E0Mx<$oCaa_X=LEacXMmK61kU+uKj!3CUbt*#u_6|GniJpN_|*r$eB<8enfVtkeX8P;&%faM'
    '@Rz?#{}fi6es}scPQ>H0PpZfPBt!LEoKQ?8t;1vtT!<A&+J&c$NQMX}EyIK69t%h_JZN>YvO$Xt$OcfpgA%=I!0K??$&&>#PBxH{'
    '=Ho1O#3AF>cW!Mz4Btfi)^=XjIs%vWDemMhQh(ZZ%Em;dQ<3R2k(o?nJ{6fi6InPadrzyMO->zccyaffCYI5p-O{AFaChNGTC?e&'
    'HTv12(yKcscTUTu+h&UDn4)b|(YBj1x@gx-`~j+Hm+L6g+CjB;Fs=J9CX7X0iaQ_ocL^Y#ia!7u)f}z|tmGD+G}b(E`0eQF_ID0l'
    'KQvRb)4g_=dzZ;w^aPEY5xaqW_YR)^?++D{goBs^_WHY(arH&=U+WAY6rZi-iomngJ8pZU;kY%5sv`ZzHavOmR0zhOMC@3NkW|V<'
    '<~3h}__!525Db3C?>pa53sk1q9G3}7)h)4IT|S-q;B+Fsrt(<^39Sr}eSpT#k|4s*k|5I0c0lWAkDwELmCVqnCgeo8Uk_%7m=9l&'
    'Pvi(Cm<0pmd1A*6LG#Frm`<|wLy6=#7)N9yRPpfRSB=K6bO9fZmjoEopqv|^#BigGFF^rwbd1zMYoK&vcx!QBN{otNZ(#|;xDj7K'
    'OReOK9QCC^%M=;&MmeD@`oiWwnq=oaZvET&Z`|L`vfyi4YlWB<o_D1aRUoOoZ@VN#iHldqF09DU#6URHvLpo&&8*gAf973ZCNUB!'
    '0YBhUJ=lb_7$jVbw~|n+Nj9VXzUs3ui><e~tcS%)NZ1htNt}&I4AKRGwa)BxlH7hbjN9vSnu4(A7GihZE;g*!GH7vHSXpCp133b7'
    'LcKZ(4~R*qn<nAxCZQIVg!7fmfx$@_JjtsBPV;&J#i0GTg=E95Hiv}-Yp2x))>^Br*K&gV8%UgzTQtKxjbxR)kq;Z`Z{Wi!`$oWO'
    'i>z$I0pU)lPzkp>U<yz$+=0smtWJm0x3BiDzTbvbBnixB7Ovf}nGQD+EN8XRr=L0f%;+;fc;0<ww`=#CRdaf{t1doY>@KLCZkW;6'
    'jfTIcjXfX6i?3+gLR{HDz8`H?O8s7pIlzu)>-bh0U$rp9!SRDAL)nUrYJA&(ObXAOkh<|qt{%T=97UJS8sZs4E@jAN426`TaK=zH'
    's+>(oVG>qT39FfeN-CjpCZTFH^1rPrr!;w^O)l8XOD8AuXXBF2J@d*lXJqdcu07*8`|Pyios-v3{^F^d{l6dj-O&GGr#2k|@1kR0'
    'u6W-Nf3D@_7OsMy>aQidncy}Q(uQ@j!WXZXU#*&~nyQ(0-ma*p4GpskawWZ)gmP_Q4GAA>CGj~QDI`S|pBN+=+2E_RjJGh^HB@%Z'
    'bpA|sJ(Jx;WjEc-n#pdydGvPno|$yQz1Mg<-8d@0gQqOsNAPxs^fLDmoxBl|=mCJlk1I+-T*)v&sj4Mpf#uVw2~KB;pB*HD3#}Uo'
    'snBK-$pR`ri^Bj?1Ck7chBwKfQBA-@Dq#<%hL|s0n2(TUL6-7eIO(BjEaH*P3z;Nhi<3IU1Ick1Kn6&@3WM*#;4%!B&H4&3#LFCz'
    '8V}<+vQVYR>s4O?Z$ADpC-?s)v5`A?S&+T?>&u)|#1gZL-zzIa+`Gp^X(trRTyM!>KM@&BGRc5@c6ABnGwgwebG+QvgzEEI&O(E?'
    'Fd&_J+PV%iVI$HJnTe<NXhmy`i2TDF9;HF)7W`Z3Gu2Q9J4^-iDS;&7(>>r>=>K%dD&O8o3aPY$y>$wbe$phnR;`nzNUT_ahMOke'
    'fCnPzROg(FI|7+MeU&>J`b=KpJmH*_vbtVNpLt{up2WZ<8J-wGYkB9%VT*&sj(?^YarPCjoy1t&V(YQPGp}auFzSsL!M6O<_yuPy'
    'T<P3~eNu|{@b|v+je8eg2jSgc{QOBpA*xry&C=8SEJbtk48KiRLwVu2nY4lWNH~_*D6``TJhL!6AbH66R&E~#TXw~9(hBC`%W$g7'
    '(NraW1T)Bo&CUT9>*Eb@xw$*IV9U;*gFrsv_!c*H^|9wlUoK_zIg~!f)x)i8Gx~Byzn0Rkozd4KN#Wv?Oxl`TX=|ni+?(5H()POJ'
    '_s(e(811TC+Evp=cdOOia+ua08I`}M*3L!6oar5_pU7jP%5O)NPnq9|yB>EVj;?6}5q_KhhC7-@ur6wJ??sh^cb}mR`LDH6^)kiZ'
    '%hdJJO1~*8^G;EGnNu{loh_Jr;w6O#ALJd9R$L^P$Px%QG`;yA1wn{;#8huaiC~I>X^+HgthpeZJ58J5kJQ5Y>?Dwqk<iSlIpcJA'
    '2;*SGNXwA@n597KQS?}QPdKD#%y1*dwqV5YM`EwR5wo9H@(i6CVj?rB$P8EZm6Gw2naHwH8Luuzs?atX&zMzf&uw^l0~1|DMHkWP'
    'qFIgZ^zKu;8BGqQ$ze1_l%{B+{f?&mBbh`~%<*KIn4Gf%TUrAn(2e+bTUKDLOz7H3kG@4Bx(jYc`)ctWR|qxqYS6B^3=I)E{LT6K'
    '>;x;lQ5I~?Fk->p*7)|#ZC>9YxJyJsM!L1VK*8w={kJ;g_kE0ol?^%i$v0r^Rf)i~AB__h2b&gjMkzGq_r^h8;KxG}zpcpl-uKk{'
    'u}UVXm`W;UlFF#0GA60wR#L_F#@Xn&a~odSFj@~1Gum8Ao6BemDQzL6ExM&GnvITqrS{d{muugTjy+fNa?RhYb7fsA7%%wVsyore'
    'KkofVDKTVxq>|`jxbY+W(hBeRxhz|mzFl-2$U|cl!S&Dt<|ir2Lt_AfG9$&96Cn+#fe?`k#B>Z|E4xqU)EO6?rM4!B=?ZxrLsGEQ'
    '0&yL~u&kqeEf6$&b3HRztkx8fauprrMS_0UNQkg<sb7yQ|2w8G`5iNYoel)hD#nDsB?^PIK4-b(q;d(pBVX$pPp$bO_S7oD=*V5-'
    'R7FbQ)r%K1Wiz+&`CAzL9Skmc_d%aYOI9PN#QDpAJ^$kM`_I3Gc0&cR+>)n32OTEM39G~D5ZxC2fET^cvS>I4wlPEI6CU3!q?B=R'
    'tndoIn*I&HpMqN{Hr8ad^?()BVso0I;>BY&gA7SnnZsh?Hd|;r^@>17L$*gsSQ)B?jqti(p~nTRRf%Lg6X3qWg_w_g3o_$cUeELF'
    'sb_`Ua<VV9t=L8K(y{Z$T+WH!?>|N3NawNp<=u>-iZWC&hFZ!{J7ZWss+@~Y8f&=Ja=wL0E~Apmrt)W!*D=X;RC3*oteNDkH;&#;'
    'ZkmbTF&Z(ej;GbxaD8t%)xu~pDNUxUVq(MXRSoXK#v6n?e><&d3cTrqyR<9{&!X`hATu!PG)kSusIw?_7NgF&rOt6VuY6_vD@<N3'
    'l~?<A`8!qDtLVHfTuShtTb<@IFd3CpMkSN6j>=f~oBEq_W_u^Ky>q7Fkh{Li-PP}|8*pc=yOUuBB`@Cng?U$s_k&0p0Z(E?qzf>{'
    'v2y9KG-(-}rbEBPn&C6fl=<}T+|FqCZlg>C&t)POi>e@AUM?S&8%4Q6Ym^8jl@-#;rPiltQLbC*+x4}}how8e2KYkE601g>NJ(M*'
    'sv)+fgfCMwjrnP&@n&+CGlo+-oc3X)%4M-tEY?G|`!Sx$2!YOoQ#W%~P=bBjD_$K78)hCJhDzUXXo3Ze+Wh$l5V??Cg*lKxAL%6B'
    'h;4u@4ux0Y%SqvL@I|^n*(=I+ZbC8ZT~5r>=on2prAZ&f-qY${&IKYB6P-^*=ezX<6MDC<XjB2Dc7CguPwDd~qTVLnF<v*i_4zaU'
    'hSB=>qGQJtvoY~!8pon8R*W6}Zq-=6E5ohN26CCVbVid$Y4RqbCseeif}iYJlqSoyb1ItF)Xo~>UTB<4&svF!v)NB}<7NM3>0_{!'
    'kanbtN$hKngH?}45_!77`O>$aFb3JgsYO;qO|W%%fxcDusLR~lz9LHXkAc#q%9JiTM~?|=XW>CYKxhb3Br-G?sFArQw}PMH)t$#g'
    'B!LtBf*xh+wfiQN$vimdHGxoAj=?h-was$e>rL%%4ne|H8G<<~ZV`GLF4sTeCTVOU6PruL<}$H`RBYi)Y!MS%PQ{kb#8!@~XVtMx'
    'VhNR4LaR$=vr1@9`g_{MS)Jir#LE$kE}PP2zg~W|X0pbu%cgZ}#9!Rjt$BaJi*=LhP>$-^KrcWwV+~AlIh9;~C%N*}Qy)c1G^IgS'
    '$WNq?W`z`+pHQpW$<Ir%vFlr1jG|-CH%8FOK$!0=)9;)>=6_D$S*N9;t#V+U4oV{-UviyR2-Za5IvwU&r!}Fil8e@9X^49=Omv-2'
    '60FnG5cgU9O5B<zX63NVby{eFp$W1xNrZjb<#+Z2a%2VN8Qe$|v(LyAp<GF*{P!mXnr2QqxQI?-{u}%`4}*JtA_FqqTJ66_;SOsI'
    '97954gbIoXoGQ*IO0e-J?r_DsJMe8Vd}lc5yyin*@PJ4#<iCk*TA;|n>IJ;bQz*AN8TZK}<o^SM{|*BvkC6WZGOPvi$VUqgpBHk?'
    '{|YnZW1^ynSLlc5FRpb{vY!&yjBgrgd_9u-p`j&>=Pf$+@gD2wqW_FV7kC~e*o4gH<c>DbnoLwFEc%Wn2hh$bN;y-wi9vT{{+-Bm'
    'K^SbM{BanEcIf=jBtjGmpiyXWfy0j>M=i;am3|Ca<#$x8_OV2sX*xXOfQTQgm^w*7YqFRsYRTi-&s%1CXk`*|LLp!;VOc9{W9DOM'
    ';}T^Om}jxXLsLb8#WJ|S8ouOWiFf9SE|yBqVyO?!3~te4Db|8jVsk)ju@tXYWPwr%W?ga61&SL5p^hNc!Vy%U5w1_)^_mW#6{vaP'
    'di6iO%Ths{sMw4YXn*oQvHW*`Yl0kq@p^=ptWWZSw%9uL+47bi$ASYX-oNUPF!2k%B`2BEBy+5OMw7{C@+nRJjHYlDn@vlH>&oX^'
    'g}_3_A6>y3E|XWD8h^^IN%yQJfnG40G)j}kXmTk{?!*?iCYRQfLStv)LD}W<D>dUa$Sa{Z@QW{Y8T?#}n&>Y6|3y2Xq-EJv_`&>$'
    '?iR$Q%VC+{?mhIyP72vgxpV;w4JL=G&>lzbx3^Gaq5sn*&{hHd^4KYaaT;hOB*NAp$4xXlw>D4W+>G<dZ`r&x;y6F;as(>nhe(X{'
    'c=kc;FC2k<*+zyI*Z@4cP<C7B5Eu;_>u{p)^FWF#qh=FQE~TAMV-iZJgp!F9GYM-)cg)6RFmZWQT;7CiCa!2=&+WL<(e1P8g|sGR'
    ';V`#MZJ(-j7i~nNebf8!NG}Wg=hkLT$GF<><Wy1GtUo=FV#+91qx<Y**t=h=E32!Pyjv};TQ3uri7rT&bpR~BeUS(Gkc~kOip5lx'
    'VL{4DTb`0g2(rg*H9CdHXObl>7ev-nWE`#wLScr7LNSyTOn7W&#EQcFHfX&3w)^mcO|)WI=BMZlLbpz`wM-&8E`>-iFeHtLF~o+p'
    'c{M7)gp+z#WWG%@?(lqfcoJNrWjiZ4vuLBNOS1ND@B4PyZrq41XrrK2M$xs_e-p_~>@>;FQVBn`n?Hrt)tsl#AKt!jclyWkr@wda'
    ')Zfg%{oK8CKmYLRwfW~qInQzK)%@3A;(W!?{BQqEx^V-yNsQ!Xy1{dxL?Y{8X!_&Zw{Z)q&v-8#9U57{%(sxxO&o17p~L*JnY3`r'
    't;gk8;j}x=gFM%O&crxE1BCnovkDgBMUK6YKd><ZOCq0db1LK?YVUy*KikKRU==yN;nW63oechStCL-ZD=FhCOh!4CQO;!4g8$qZ'
    'wF}sXyU2_fM>kj|=XB9$8W=-9Wyqh=6@c|GCV`2`rDAeNRcL|o6g!(+$mFi4a@S8Ey`8)HM&s?ArqPDmn#}jpv*E&(G8>mLx_vIA'
    'aH5h~wTW7_=}yMxmm|(#FV~)_e;}1cr9#W#ue|&fCa#2vE17UiHB1*WagDd)8s8mp$2Gp6lzbNdNGZvz!yc$4<+am$ews4A??&Uz'
    'x_@Zm)<q~kq)~X<9X#Vt55gr;sozy_hD?87n$;+m{)1fFs8WctwHLl*YhN5&lZ3?9x<40NTm8t{8uF@v3=Ob0`OfkHObzQ=IUCCt'
    'urV?W^XwSfS!^R>NhGwk^KcL{0=|yKpaBrXDu9fG)M0+|`y$qHT%2{l{N<2!sQyA(hiozHsGm+`;u>znHOyvZkKyB%k7SbgM(iWS'
    'Lhex~!Z{RvoFk`Uz4SNhrHxXBxaI#vNeDiP6>xMUEo1&eFW`~@=8!Geny?H&08|0AOKgI9&Yi<><7t=HGnS;}KDh6klySD^{C-lz'
    '!W`}^*-U|i8bAxW73BH2i91SxA2AF3=T>KdFA)&~k2kb0YZ+bPEnVS6ja%0`<z%W`sOlD4*ZLq#l3z61a7UB<ky@h3{?mgnEF$Kg'
    'b%xJAhJ5Rl{JL<-yW!G0wM^V1{Fc`y01Gy!x&rj`h;*HFZ7uj3NyyGx==mAM^LQ<odc8kHN)Ryf;VvQ|u&YR&!rc(!MEd3M?GC+9'
    '-O-`1kP6RH0+gc-ZYmq#%rH9C_V{ye4cMuL+K<pCqFheM1uKzfe+KqrFb)k<7AqzHnb(y}syJ0gy5I3WH-wQ21C8ka!mB!vGMzg%'
    '6!1a6!$K&9vB`oVzDO_M3<viwBpzo9pGHEhIU{Fuxs)#Vj(W@M(GXvtjw-I3DcHiOx46|?01IN`R#9=QCK{NcEmYB#+i~@$wxb=t'
    'U~k_v;h;5ZXY*INo`kH&XQ%_&r%T4g_-*5yOlc!k+ISPYUE1U>*>N-DpX%MM?M!Pg)!I9=%i`YI=kBw+i-rNqy`wn_=T$w1_WuQO'
    '0@*Z+x1K;+r9@swbc{DSMZFB2*vVmu$HkA^_n!0$!d&+w6X#UkW)-fg2sH?O7r<3okVVJVNvydb9wJRct9g@&Rhdjf_TG^}_*-K#'
    '9UU<bdfsSFramj_aKe4F&2BQ0(47_`*dSMT<Z*|*UyvC+vWzBa7`*Q_(LiUw=x_w7snAv%Ny=!=;|3A>@-Zd|r|q=%n4sgLwR^;A'
    'aR3UUOn}vy9gbdWkF&=zIA}5zU~GgS5@ds8bTc=IG~NLAhXWGzr*DAa@`+ThNPL*TM$w2pv|+d+<Dnr%(SbeOs8N(ZOb%0Q#UAS9'
    'ii%G(xFY7EL8CZ~Jxo@E1fL|T6l)&F8x-pw79}dyf3jAoh<X^SS7biSM?sjP=#RQ^1&KY7zz}_0RDEbL{siWM@sEYT{RqZij$r&1'
    '2*y7ag7<^ia0K6vL-2m55<&N?5Olwqh$GY}g$6?SJ0lQ)e<T9%*Mi&}fWHm__(vfCe?0>5k46Cg26#7vGlq!q!1zlMjK7APfE`v_'
    'ul=}nKL%}1MD5Lg@aKc)FY3=zDI&Qpvo6&N^L>GM{zlQ0*~J+CWF)Wa=Dg&PUfaNi!40s@DR3PQJB~g*$I6jnJAr3QDPI1<MnKC@'
    '-iMdtQcFA0u@N4yE3OXjf>4BcxS0QfP$&?Jx$(#Y;U9oP@ee!}BgrqS{ebXe;U9HCAbdZV`=w#=KbNx|1O>W-CkJt*I~MWCQSd`_'
    'q$m81oWnvDeU{8628bgiq)R&ci-KqvmjKV`<flRaT+yJS4?^P?F&YVuF5IQ+Quqv5{AfrNr2!)Z_|Qw#CvtuYY74IxYjLW0ZC$AZ'
    'E<g(v8jPfeW;C-xdNKpFUMX%=La2D$@8#1VTP6+a02u6FBn_GX80?ROhQa_eM2O>`6Okd(P_m5i5Qqk?QS_p!$3nwOxB@&(TLD)f'
    'aszM$@qUmZO#brE(GSUwxgX%|2rJ=^(q(Z+84>lxamS9;qSv751^iNI;#c)3_+{|^BBY=N(SEq_Vzt(Y<TQw*saJ;1lVn7UQ53EG'
    '3*?J3B32y9-A4oXD(Ql+viXs$V#}p6P8_M-kIJP`)E^y{f#y=YZ!U#^qW<V+TOfK8{OHLR(6jxK(4z`K&yLXf9gzr1N%FgSBRCzq'
    'L}xLS3X=t>?mPy0YpW<Naw3mN5%f)gpl^s}_l+n`M5-Ucx>%`uMe?N)=?n1SL(K{C;Fr!R#>=unT4OL?wv4h2OO-|BfNgO;0xSRE'
    'o3DTH!*2?~%GvO><*QFrtzO;E>N<9t8X9*swl|tOnwlG0I!L%&kHC$x0K~nt$P44nnKD<y0MbQnfC@LM52l=ioNELQK@Jy#tb>t|'
    'sgMocf<5q+9KgC4SDkExY2XYd*TDeJ9TMvK(LIxQr(d``{oLK@*E~<(<es?wK7zu5nm-bXTqGQeBn0Fq+hBmq;oz4fjb2SJ2_X!~'
    '15nLdAmtRmaGa5cpvs_#LlMK<?ZbnXW0pZ~^InXhqjRfs(8A*V7W<F|p^uXmhxJK_<qpr#?M{1-eUQbWZ4E?BKv3u86EJ|<GO`y2'
    '78vxwpr6-yTD|H<R>Pfocr+A9<v7GEC+tW$jd^vZsl2-MD6fWe@XE(yyav)|j)yd=-7t6x29O<)PxD&sXS~`=uaBCN1NnB^hgmsk'
    'KVD9L4W{^O5&OJS*gJ`SiVQzJ$Pm<KoZxW3W8=>qIeWyFePz}7s+rglq{+ZFr`4y_94@juvBcx2ilPvV#D1s*_r|19c*<C>tAWM~'
    '-WR5Fr<6_^uBE)0LgSl036sRcpKChXG}e3R$oV5PhQd+hEFJ}cyDx6J)NsDRMNVO(kq{-^gZ5nD&a9#FS_a=l;hTO#{I=uW4tHC-'
    '8{b6Zd%YmwHB(#Ygz5kw;1eA9ciCMJh;xl=?Ns}<t~a}Ayn(@+D7@*P$lo9T-EsG!E;rsp<EA-bLT1fYYRy&}-^Sp(D0~-9v@^th'
    'irDXd!t4f*c=z0LiiLRF%8AGu2BvN=RkxSMjSPN}!Vl8s9>#2?%vSd>p!Oh*lYDA-{`wnEX4`&h8|dr<3~r)u6K&~dEJKuK$n6|)'
    'gGc-r=vQ6z>60&<95Y->I-fM7%^8)$zEGZ0zCxaJzU*{mPE?I5LBDznmb<eMN_Z#L*h%Au7`&UpyXk?$%z&L5u)B{PcY{a#1P9}N'
    '^6W{M;Y!kY(o9_OVg&EZsWOD%y~c~sUE~6^mNIxHg;&0v`A**TyqlOCucYxEUWD#Jrfv^aw}(z99xX!mde^|T{GG__k-@&02VQ&q'
    ')Deh#evsOEkdE&R5tDm)nLN1Kn(1;nbz=}5?mC34UFA!^mQHO5l77o#9PXXtJEv?nyXlxci($B>H=-a6cl}=i3^%Xl|L>t3qSqmJ'
    'P;s+W5q%~Ca>?Tl-b2hKX5MOCT8F6&&B$X{y5~?HYX%G+*_K6mP!BjJ?I3?I@vd~?y%vX)w4W3?sE4Qn3zXL01@C*1&9`~a=1*@p'
    'y<v32So@Vj<A<1>Ix44*PO0P1>5&^^5v40)bQP4YVyc1G)jSB3C?hzA4u|3$JmpUh6rNLh2UOL*kyBSHdAC$rS0VGWFqV2h=3A04'
    '*iSesu%ED>&DN41$qVD85VgerNN~Cgjeg0G7ab-bSJZ6(!vt|})E~mnv|X|iZ`A12f7ZpKQ(_420BtFhUpk5gH)i<KQB+XUmyV+T'
    'j-s3k4(}dH{!tRhFNO_=_k}~GHZix%RR4Lu&@=NV*nhldW<v6qVr<VvhpX(n$HoR+W_N7<=(fc!DUr0MTErz~<E$a+ad>9Fzrf;U'
    '7cyn3338r!??1`49f9uY{_^S$-_;!mPm~;m^pdCG&lh0uO&GiggO_0NEy3FS9T=Qjv^Jx?eXQRc<uA_oN6d!}vEqv}BBM?pIdx<#'
    'Ys@hdnKded7ilz2Hcj=s-aHe(eX`kg^qv0e{qI<P*JeyMQ}NqZd}~IN=hlp>xcU<Luk{8HiZB1WzPvSK(G>hMx-}!>%Ud%-%){N9'
    '@#*qz%^<>t!vo%&u^!!TvGC@M=RG%P;Ggs645d-I_~r~kIUJrQ*)2uh1K|ta5C7TUtfBhiZr0fO$Io$}hC1kd8k)~_pGIUec>%5{'
    '{>bnPf#KU1Vka)VKZA7fYTrkP8_(&c{c&VDch?0NXew^8oP+^{6efQNgV!Y<AZvs-%Z4KqSxYYho+TlgtV1Oc+=wB(5@Uh*yYN<w'
    '+i;2fuV3DZ5$INo*d!o{hkP~0Y-;A2ZU1aY09*g~oIk20y0}xvdCv=Iqy9Q^b^qjkw=UO%IK{uXOkO!Qer)38bmi^RO|)+F!dwR@'
    '4}x5GbTuEv!D}+&zq}@6d31hxO-A5rGRU7uME#D|L3L(=|IwA;4DNqImi9B4@JnFwFCLg&WI^#lAIx|c3K3v(<e{-ZN9~0rmqSme'
    'JNyUz5-D7q`Fx2K{v}fQg1-IBLJCLVzCM4xf>?C0MY4h9UVmV4^8e-!VFKZRbIxDLFyp`QlCmi1H~B9xcyBSAdVjH6h)4L2l=>lj'
    'KXvLUMw>@z^B8TxEp5SM)t3n0Um|=jIuQC2;aj*@_8@#OJbdv-_a;A(EDMSZp>k*W?>9w(xglgV`3GLm5FLj9OZNW@lt)cSD36xq'
    'p*+H~4BwK_nX*KS#m*ZQ{NT$7HZ(&Vd_D)p@T^CVkccnI6qErF5>@|^2#J4A-{mo&HHI$-vy)K!K@fz)>v4sL#5_==k2^g!$VMNK'
    'ln7+-av>WbCWk0wqrYs!qc#>m+2)&HBx<7=2IE|I-h}+Bc2djaZ=muwOb^WDZ)5UzQ~A4Z_RQoH?zZ;Z`Fm%wjqd#iZf75WC&wA^'
    'sO>-XiT9VVjZ4BdlK<N~O}93a63icrk;LF8Ly9dD^`8|{Q!m6|Y>)~t7{ebi2IK4!7>uMG3nZodYX|^ky`7%bTWo{`IoR#pyu5rt'
    'fzA*I4{mKGYAYcshVyIe!csK>N|pJS+Nl+cVpZVnEdn|dQMaID%3$l27wAmH?{NwIM*iLI!)W~bB(<<%nV-@o2;Bkj8$(<RjS52X'
    'i18bRt9Hs#Rvsewjp5wwvCxNP0dyn0O!g<==CB(7@b-&~ksO;pg)M-|E`9&rsbBG)GxtWnbMNA7FlKa$y9(g``1N)&9P?fWpyjj;'
    'N*Dnl(9m75<UjBW_RA7+s7De)Epm&!2J<e?3*p&FEew`IW<#Kk@qV01fa}-{c~UC2z@+!mq4S5BloIftJEdf*^4f+sH!u|qR7C?*'
    'u?zg?uGodFR5EXAGF@xk#U@(w1Y9}=EXdD_rH$6K|0jTY{7rOLW4`ns@}-R>0iYgleaT7x@;Ip^Bu?7>xj5<SN6tx?0~xt8&Y8b}'
    'bCM9VrkOm5LHmPfFN-5P#gHROLny52ctF+!aU**nYfAag!<rr=l;m%sa~jj7|Bx<i%>4_8k|g7>!0?ed{_=GI1j#4i6ia|ZFA)o5'
    '<ohMs<9~LvM=}``o)0yXkduT0;F#t=$QEHZehqeh8YZUq<%idgmuZVaEMbk}T`z;3x%(Y!a4T^Lpl^beSO!+&$Y3UV8PKFtU4jt`'
    'uYWw;{qx*o2da}F07fYhMuhwHn(HtVHX<F7nS@4{GO^=M;V>g)@L%8H6|^Z<ltLw;@^2ITKV7m);;&P+O1V`I{<~|HhX-l6lSQ=H'
    'T|<Lr8veWvgSTPuOBnnL1~*^;ujM3v4TIkZjs%g3+wWlTkBg542N$c&9Oh#dQ?J=+{w7@TUO|kS*FNP?`W#o!>*ZIgCaY%j<&1tU'
    'rC&RvuSGU&ek)xat=R%sGHn8*U3E*lYTD>-wYpml)7m4W^7qu*xu}>ky<_zgc}!IK?Wpo8^Q<oFT=>i3W8t(e{f{z<zT&QMVQjdg'
    'Y5XW$qS3t<RSt4+>&&mC^z~tizYkN_$0`eA9}fg5a>q~Qb)6+%?|d=?2I+7X$CH`xcNPq?VUUA)(Dsn0I&xtYz;^n8KA|ztLU_-h'
    'pq`wIelE<G=UJFA&%)%v>ny}P0YsW~KxcjrUT2gd<za3m#OoZy!W5~W=)x2^4|Oq$+J_}dMaIL}Gzj0h1=A?XKS^Ey+W9asK~eij'
    '6|RVSXfP-;9~Pk?Oi}a@L3RF7uT*Ts9!Oxw0d~Ur#Q{49umFIaQm4Gj;8Z}^PG=Yb?F>htoj8Q-bSe>GrwRdfsu5tP1_5?PK)6n4'
    'Bm(QyBCt*!0_%)|P@PUa0_u!LK%E8z)ER?-I%5$~XB-g&!gwMUgb7475s$z<6Tz<p^ec%-1aFdwBoL+$$skN6Qb3qSq=GP=NCRO8'
    'kq*L4A_Ih3L?#Hci7XK25ZNHiC2~NRN92MqpU4AY0g(^FLZSeKt3XYKsHP(DYZdxc41N`%UnN8_NK;CbfN(WY3c@mCH3-XzG7we}'
    '<shsiDnPh~s03jZu?B?IM3r-`QR1v2;=uB=mesadNUM3U!O}g_-)^@LTF1bbcv9~`v8Eoot<TzDa@b+FiECn?4O<9Fx)PmiK<mPw'
    'dfGJZ<WA;i6)5*R)#LLo@TQdc!J6uV85Cvso$L8Ql<I<W_AbmXpT@8D2tRwpNRcu{v9tsbtGZD0fK^RMM^wo9!u|5;L(Yf$<%<qE'
    'pVBX%A>@22zkD$({I0Pp%oi7OKDA%I_!Z_$SRtK>E6kVVH*S;t=2wc}Q>x$jdYVsg7GjB^{XKt*iX472L!D7Xq#tEjA?MTj<;xCv'
    '2K$e!oE6N{Tt5!PpNA7*Gi1y6>#qX8{wnnAS^jhz;uqSA{Ju!BUkxRGPo;jnzS{3yncq{nfPeQdVFYMh;{A~&-ivYiArVd=1=89A'
    '?=3j(PeJsjkW;iB;}qW?PW{z~SHC@f?fdi3Ut{sIiq)%6tX;FZc`HI=zW<>N!Y!ATttnr<nuH4gi6d<{RI|%Cg?T$V^&Zjql<wc2'
    'y7$r>Rvq|u*3oE>YYSQ7RVRTpR8HFMPO=Kdz|n$~=d8-=Fp(oRo7L9Os!5Bv*W?_4e^@1iZ#E5D9Zr-6K7lko+-Eit0X+{7TAk=6'
    '8`flV8qFjZ5B75w5@N?&SbfjQo<R#r!`Bqa#aUshW9C5wAI;)0<FK7{a=*IGBfYE!{W|G{a8VXkg;JPFtMerH#^JONcUzqf?x}Ck'
    'e!Ry?4suTemJ<kvTJQwP)WRq8h|_Lz^pN(!K>=X3(>i2fb*Ll`-(%Q5JTlBB;BtT+1*`Y{=Gzk`i1YNHP7rl;#4=)GBLy+NR+7~U'
    'o*|6BUxH)yLB9muW`~8NWXOC1C3hfOOE$_IhmxUgQhStrLuRXuHNcQF;f8lsS)Eq9&B4Z^Sg(qQdkgQeGN4Re@C(n??Q9Gei*CC@'
    '7v=TXM{G_uUJ&gqii8KUXafT}1--VJk3sx?(rM}CT(JHx_)_QTVyC&AD~;R?hok=Jh_&YkH&`J0xYgod)q{30EIApE#T^#s$gpX|'
    '%0`fuKGNbCKtsks)}YbsK~w?Xq(I8;8li2QLyGo_0`Tzo1@a`1AAS+;6%V50hFL@Wi%Jhj6Evi7$9n;`Km-RTG*(OFxwFx6qw*K='
    '*~B!2*OQcn@WW>lk`Uk(7dw}lerf2!&{PhcionK`U<8B`GSjK6IUu3TJPuVnHIqvapLj`gLG#^6<ZR46Osu8jE8+9q<kU;MF6^2('
    'Mkgb1@`Sm><V!^tiY5-yi8ZJ`PXY&>T)`#qM2yhMYxs!W7j{o6_#zfXECNVh2#J0-J@ZP$s}WO;bb2kaq41`Np;M|+iub*(%E;lY'
    'OVYDBV~f;uuGMMjob^d+n&-KguWJ8={S$lXlnM@gJv;YG)2mHW4Rm%5jL4YF$hwm7YQmJB&ZtC1`@^@-X6K@0v$^^3Zx;WYgZ^gD'
    '<`==gIlRkQMy{WW+51T;TsdA>GcUoJ*<6F5&N!aJ;{k0Rgeip8#ElD30EfxLj}&)O@r3j0S0=x52j8?<!KL(WRLZm9w$dEGH1K;{'
    'P~dk2Qm|}qi7uSzBQOC#uOzsl3wlBj{e+AMgbiP=jXZ)&mx|P<3s9e;P22}HEJPX%kAQ~oHc>(B5z^pG8z1_&7vxF|`c@pg754&^'
    'BGaSgduS-Ta8Qa$0CT#;2sTQ6-Y0^z>7r?6gc^)ajUN>2^2fJ=7+BW$mJ<;~Bo9C>0({d2|CIs3T_@V^Z1Gat!~y4{x*`d^x12V?'
    '*0N39H$<Es4A2uT+D2V~HX7PQ{rbD)M2wf30Ch<N))lBfW0&YpY;k{<NC;~SHmnG#UyH;JdO^R&3Hmio(61#S_A9o6evNMv1+xd+'
    'wHN_42?A=$L#8Hh&j*@634Ze@%ow(k`2%VdpFiR=oHsch4mXCcpgxR96y?m7qP2w+No}GK=|u9%S196efYl)o4Jm+zwO<eoOZ7T#'
    '#2<UF<3wtkDA@cL*y}iv)+P#8-zE+ppU(5O$4yxnk<lg!OCP*<h)nPmvR3rXl}6<X{ABwAd~<Q$rX;f4#3Ap)K8GwQU6vfCBy!qB'
    'q4d8{8gko2;qxC04S_g&9*}E%oLyy9tw?%P5J&u^H(&bgqV=k}Bt*WKPJ6t7PH}*J6;aR@FA7Fq$kVP~a@P~jk8_Pt)7m0Z+A3pw'
    '1%?ivaGwee)VxO|?VwRZ6nA|_l=#{WQnrc65bD-;k^H3sqj~l6rGCL%5m0(!b+wTGWsjq!zBp0lTggHB`$f`}qrR;0@5|1E0`A%w'
    '%sj6V+nNEsRK$|pi^ujEjx<I-!WBzY3hnqGi)>^n%cV%_T=O~Bg`ohmwoA0dkzEF&iZ}Pr8nvJ6`>I4|w3Mh8jB82j6C%=OkH}cp'
    '`i?G_<baXH+Af7Lq5?BYz(}cqBV`aHYFFNm{@kw-+nMb#!IZXIL}--}>xlKlhGod4zFntoN#3d>Hu~|_C}Y&}N2lOzpQuc&AT|m3'
    '?f{?quqaJYV5HiJ&0d<o4x&mh9|uLg@$%=B%wNtAP_7vFt!rE2Fk~5JZ2@VAA5mHLAT1fJtR=@y6hChCM*WKVR2pFKBrZAXi3UKk'
    '^U=!H0d-x0XlMj99Q%T3&;+1it3YS4{MzsUwVeo1+cwbRCq>to?T?D9g+N7904k)9g^Hy{e6%t8k&bxrwIrI@0b2d^BbKIR%aZ7$'
    'iJgFkXTKmC#QQy(?{|aIuzabK*j0^%Ji83U?$0&5q|1_e3|(P9sRyiFn*}S^b0VDluf(*DM6=%t@Z7RjywAVyGY~DH=D!x@HbUKA'
    'y`X(x{|})PY-U<VgVXug`G}4m&oRcBmF-Ofo-Di|T4Rj2M(_=`3ckUM%l-!9JEuLNw_dzfzDHsMP$eeo#u9{Yu7=R>v3xCY#<&$}'
    'dlkz%Er}!AJ{K>MEsK}Lfu8%8$k%BX@R#j^Z-3@d%)ce~T(Sjwt}`LZr+Y!#vmwf-x&Xaz1ZBJ;DsMfGxgLm$4nW0sg4Qx7`tA2s'
    'EBNoWTkzd3{0H#OIATAj`QqnnMT?*nfA?5h5okUh@Xbd+Ppg0)*CU}vu}pdn`q8sTK+mhorpK@(2U%(-9Sio+odS9Y0X>%=%}TLw'
    '<qA;p6_LD$h%UlZEnPv*CkS&0ImNh8H%L3N#E$#&GB{e$vI1yybVLu)>qq?$MM{x)-xHQBNrC-7GLVGFr=%77lXz~{gkKb0x;X;p'
    '`M+K`pYAcgeB)Oi{PGPFu8;hi`8TfL|Hf(VO@WLJvy)bf&B>}9X2$?&8MIpZSS9>@+}i6LXh*kY3d}F>KmQUe5gzxBg!8f7wVy0z'
    'DUh==(tex`>#+}x4B1FXKO5$7T6>P1WN~OPXtxcXERd1gAjMEgPQnv45HSu-HD84R%!6(Sogck+?>kc@JlGn6tI)lly!yeZ>mPjU'
    '8?~MS*sx>f!4ZoCmGLPgl7nR6h(c7~8~fD<m*2Ygtt<1RKPRCA30)Any>TD+0^K~y-Ddjs^$%V<$6Y;ofBa|jzkGH6?bGOXQdIDV'
    '-*|2Qg$eG?QcyeUbtv_sOHEOk_s;$N{<)vt8~q7#^(v6EVP;#;fSn}QczX~uX8sp%aaC{;)6ah}`4(r<imqbi%AbFJ;{IPvc%l()'
    '@BHxIOV{qb_>H^2xIBOQ<@?Wl^`7f=0mkZi=R)TI=wX}1;b8G&77}!~c@T_^zr{QRKB-<`kL(IZNXte)i!8{+p-aHWP<&jEJtt|y'
    '#C%#oY*3dGA8siG=w)T*!9hTuhBG}SE&W!z4MZz@yhO0_?r!@DK%xtpGlun;ZO6<G&V2DXWWLDa>j%w4-M!|GY~ey1Mz3jP$@)P%'
    'XsBaji8rkl5b1y_&ObdTnW|zc>Zyu)_nr=BPbamf(|xFWW>1g1qMokkMW$)2)OH+vOXM6jfq91_#zvmx=<cx(4Vi7dfJ%7IO;&IN'
    'mH$n`bJ!;}>v!8n9F~p&i)C=*B5zLAwTFXtZKuy;Mk)@B*ma^v;FMdWSS()qa27!K%kINiRxx6;Ivt!*w2al9JZ7~V_t*j>OfOc^'
    'YZ-K!J>P(w;_XMd4?w;NW1%Ce0d{Jxr&Dv8@<yt>@i#p;GjE!I-~YRQw{idfdF1wv12bC>x)1fz<rc1Mv0Cpeft|{AFS-zT9Y4F#'
    'K=$h~nYYJsgZ7y3&O`1>Jd9QO%xOV;kasR}02ggfGHj2QYtPN>-<STb)P3L(y`u{e?ngD8I@WlQ#ae`zEgL>$wL#Nk^qQN(XqIwq'
    'DUfsH0*w&J#n9A;oM6BLCn;jnPvYwdFn&qfMlf{h2A##;r^xkf1J*wN*~_Q6qDP>!!-wzu-3Pz;k%s}C`}w^WPu+j+-2CZlrT1QX'
    '^~3QOxht5_6+|P@OQaE6opY(vK}D<3GndqlgK7OTa0z@FJoQ6r=C8gz|NQsc_qC&z3#lo<P@_lSFrEL^Yae{;YW|R;pq7=FtzNwv'
    '@lU{&=dXN|dxx^mfA!+MAHB+DM;9@p1u8vV$o$gN1-Cx)7e15l+?Cu311LWW?s!I*ItRVa*}6}PyfA+Wp(rM$_Ys^9hQ2#T)vw<8'
    '@RwKbfA{(Ozj&F1=YN1v*$3gE`Zeac1-d}P$|_c`25l>cVR<DCE7!uXrV50LvKsh8QLz@jQLL#3k>ns^bLADQVO&^c)oPeNtfssS'
    'y!2c#eLn#W7Vf6$UvrB)#*-(#56AL-$Q`(AsEvZ#qoM6LcZD=^TUc<9H1rQ)4fbIRw0B2-gn)rMt+sv#x-puK@Vw&USaqw}X6fa8'
    'i&@q77NY4uOLKeOE;fv)Yiet3;O>U*Mt##yT6<Z%-agcA2ke|YfvyJa=|-mN<QSytq&Et=IYc<^{r$*E0@A_a-A<bc*3MmG{VdGz'
    'H5fbxgTI1Vb)Fo&hXDCiWB_ji%#1UwXH^`I1M&jEk#_)Ceb}&iw5G7iHpKF}%_OTpJdnE$8~ORZ0gIA>mb2J?Kn!Ry%Bn!d{j6@!'
    '-lqDUrnbiB22*{@-sX1hM(%H8Uf4r35<#}Kw70kH_Fb0EDxH=S9$%42?uJdy$RCiZ=bz1kPEVYHk8{BJ&&85ofwe$CVOC9;d#(2F'
    '5vS8`BS&CN1acH`f=WOSSXeFcIxzYCSk%y?;G_xpo*-O0R^#bK6vZlGw{t%up=XI8E8c8(TDtA_BWwipC^y+WkK{|R;wY|Qq1#0a'
    'q#pS{2yYMt(j=D#cBf7N7lo1{cx*NTQo+aZsUUI-7lRV`9-{}l2TcMe538-ujvT;Q-04Y!t|(_?d6N9l^H`k;-T4AXNH6l2FG%3-'
    'F%O4*00)SY^YZ}XpH*>pn-5z0oZjEaWk&(WvBP`yxqaA)u0Ag#H^BbE!Ltca4JHxy9xY2i{^dMyJmQcEz2m@b#?iI$s9U{xNVrsZ'
    '>qMgnN8bn5#W^c+HE^y)D491kY!qmXxf}L7cN;re)*)wkB3=9+j~n_qOw3!vD`_#vTLdu3e}7JLS08h(;B3KI!=<M4O*8u3(ePPZ'
    'ds=f!b20N$_W5kro(bcqhQ=$smvHB~)2rMY7F-%WNLdEm4kx-ae8hWccC|aBV!EB#V5Bw}X}p8MJ1M-A?(Su}4^!QT-A73`c*GqG'
    'lebVCT4=nL!S_=5Ui#o6=3ozXu*ZG)h#NfOgLe(F=bFzpyDG2LjMw~>xOV8xL;pnn{^ajYx_d3Op-*`4`?mAjCK{%WP9KFgzt?fM'
    'TJJx*f9&K;Ou?vXE+!t`alK=z>*gLhrbT$ab^H1D32Z71-fms(ZFr%phQ^B-yqv<zr;gr;x*6qeGrI9|(6qU@#B)!decH8yyH3wd'
    'bh>-{=(zq-`HLFpWdVAVyJCFI42s3jt>)$4cGtSLPxUfY+o`JU?$$jtPB3@}g?G3+54rpL-8Q=$@1XHv9~J9qd^Llwq3|`+88_-~'
    ')&YsljjsXUgVotb6$?pe+vk3wn~v)VPKxIi^4h89n+?paE^1eoyKjJww=TMfeC+5%)KnC@hP>jgAr5^Bn5&L9Gz+`F;e3PZ=mhHc'
    'GT$Zg2{YQPg%`+Y!0Y3)`Rn6d>!uA%%?_$&2aWG!@Ky?MrH%U-;~~m;$lVLZKr0vn3on~LKs6qq@q-Nh1cg6A_YE+8LsZ|8+xe6m'
    'JmOD(f-i@FjnfUx`c`T^sAvy^8!6mKcXlzIJya(cgh$=r5hoX<Zl=~ZyZ3c6`-Z4}Lo{w<a0i7u=#x+V5eSG_o%AE_&jTO<N?W9E'
    '-0_J-qHLAk^^~HVP*3+V8(XQ3zB=7qX7_*<)pmF;I`&-6*_yHaGtqgY_$;o2-{WHWrONY_uD;O-Fe*V8D>Y~|t#y@5XTMW=y_Cjx'
    'Fn9}vx6pe#n7y6U-cEN<uNyq#7VpSgR$6yv)eZS?Bi;qoH8Xe{g}2fB4>J3op!PrE?jLZ2N8EZBOfcJ7o9lqPYPY*%A04}YR6UDF'
    'a~?+*yD#;h@1N+Mj=B-+h7L&E=c1y|C7ewdTQ^-sM{O7ln~O4>OF5e|_S97Ejbp!k`rW7LsCEzwM)b+ECta~KarvWQ3>!S-x0o*I'
    '1q9CGk)8|SjT5_W7;d(qOXl~WXjtt;*j3e}3RPGEBH?x87xkCo&&R(my(*uSkE%iU`Qqcw$6Y3`93MYE<%Dn6!#98>j78G<78>uH'
    'i;6wtWa5gbxFRO1c(iWL!#sD*=nF>cXEoZ>+fQxxGS1QMv?gy3#5KLpbf(9(=ld0|9M@5oaw=-Ng4S$eG!2xd;h!>ppZB{w_r5N-'
    'rh(R&=D?h4I@>hXGohyqMWc<gnyAw|PVL~B+3T5CvnR8soHsH?chH&!9_5$O6jGYPi8ZvQ3|6<}g&k)cuK1~_8%OV~?*fG~nqErN'
    'OCKI&4j-k!5I%9zt?6YnPkyA8=t~~xBuYITP-hNLWKFff;Zy^L6X<m7S*uGq6I(c{=2$0WmOH0xH_dcR>jGv8`cgTmoW^cokY#R}'
    'OUPjo%5No<gAZxGX{QsqkWV3)c7Qu@cbQ$*UonguChDf@+;|d=SNXjh+c6<$^4C%M>p0YB!JFoZ2BxT<DypaP2ERA%<f4gQreqsc'
    'vJDO`&y+bZ6P>?s%9tn2u$8O5lNfhB1=pQsYC|)Pw=j4+g}2iOI++7z>Hs$h+u<birgrBwyZ0Yr_776~2WfnW!AS}y=@U;fC%!_R'
    '_zIZg+oapU94Fx%Z$fh%^6h+AG>zvlcp-%s{#1G`{LS!bvl}m@@y&vQ8*Vz8mTs!08?1JK%`x~<3O`C8Kgk?_mOB0{D0-`O8z}lH'
    'EPA_i<rzJL?C^}CAQ02`&ifj`kmbzU9n@M;hHOC$xzCq+<8&pnu7z5+U<vQ04tBe(htU##1hNU=;1V*3f%5}srsjE<yH&2;V0~in'
    'Y6`D@n|P<=ddJN&H(pKSyXTTpFV$SAaUGn-=%iZC>Cx-l$id>dFjp0g7YbriC_LqI`IYMNYPg1_0FE%1kbEieLLwU1y-c%-YBm9G'
    'MkiRs25j7T+{95dT>0)<=jwuEr<K~!>fRSjDDp`kPtC-v5>B6v^BoiIzNwRveyQ_9=S1O53UYW&<ef9QMqMVZbc}aQwY%{&8m|SV'
    'f`N|2Hzv7+N-mkvmqG!K&w{QjJnk;ugl=TneAmNE<7VOt1ibVjdC7U+Igv4yf#d;R)+=&>CY3UHC52bMo%v4Q^}L%vVyFbm#au=<'
    'bYq=Zf1{V#YNWOr>5LA}5!HKlFn9CI>-wv4lW{*KuQ}gz-e|Z9dM^txXTL<Q=BWmzvYD!c^UvF}>s<rW@^`e?wKtE7EyPFA(l`ja'
    '>%fHr6PoEYH?x@?CTfR??zb}iB-Ky4pL~i=c{)fZmZ45u^GM3b%DqzaYRyFF4Jn;f&)x0_)2CB-I)_>RdimAr$?9n^?s8~+-CSx0'
    '@}t&FuccEPI2T>tHIFdY<?bs3;{#KB+;}<=Lhr_BGx24&;>)J;ZfNQF)<uHZW$Bgh@$f16blHtEB%U?$uTdB8oZf}{zR5qjX*wT8'
    '*ZURbPAZv_Gplz}t9R1)E`I@VBLuVDO0C*T<J;Z`tOKqbM<yyDM=eE7fRpSFE^-@>lv4?6K87l-&vV}ze}l9l=m`sk5Ea9hN>d;m'
    'ff}g!Z~p53bEh&z&kZu?N6&NG{tv$S`UgM!CYR_BZ@)Ny<_G+%d#-PM@S|UWJk14iPVE8jYG9*$stwN_gKVTA3heGg;4S|JZr>6Y'
    'Zr^;_`k>CU6m{eK5RWvSQl~TOY)YNYsB>?rbCGBOZ)>`v$>uKrxTDEf{89Kz@T4A$!gZL~XX(O<1Q*VYNQL;F;vW*C^ABU4LTrB#'
    'U3dq^U*0VZ{bFC^($^TN#d3)q@Cxy+ptha-Ip)!5bAzC{Ae?*!eodH{ME65NBnYH3V#6GkK}(O5jFtGnB%!h!?BMy&>yIfJFNGHa'
    '1pcxx#}NFwedz0QGwK$e;)=SBXWqtBW@C~duZP!mxs%G>(G{ckTukbilSwP1(#obPXJWR%#l?RiRC#Za<=9sSg=e@5nanCGv+53B'
    '9b`}(MnrUCf{!Q_Q{WR4-X{PH{bnpbU`I3)!Bl|f<8THcAU&iB-R#xSd9X29Y2R@_XpA`6rx`)|l$&=>@4?4&lDP<Y2XMjpf{9)_'
    'qGD9K;EG*W`5ioWakt>!Zuwu~s9S;>GKn##;6SE}FCptx2G0o*JAE()B8ZyUQkb8<PcSScAQrda)~9_^(F^V63+d(WH4PO2R!Ydl'
    'Zt_7#>tZ!30@i2<xkkmZY77flV{FJZhApec@PIYOhg@U$vTDQw)|eP_jrg)^R0gauIpi9Z;x!T~qqIg?Vrs}Gssfa#UQl9s$R(-+'
    'l&D!yVrIxCY66rPv7p54kV}jRP-5hQ5_3Z?F)~1j+65)%hg_mIK#95qB^HKUqAoy*Q42~e3c19n043@dlvomSiTY*Dspv&>N{ecg'
    '64AnPgoubnali%<YC6{lWGAuO4MdFBQo&1ypbugf^g&g~eGt2>K8P#f&9j6UiUCr`6A6OUK8!`lQn=8KvRyBDkf9TsS&a0-KeKXl'
    'm?TGsqBxKH7Uscx!+E?noX2{@d7L-35Y<iTLv+J=>^GGFu1@8Hs6+S6vN{N&=8<y{z8V|h2dhRNhkFT)5E^bPtMuW*d2B6uhI$>W'
    '2AxOs*g+LGCpw5PNM)sV2ZFC=!z?GP4$ug7eM|G!rfsIJO}iS&-=gM22wPST&oQ|R>fp&SdDnYjOg;&Nr(p0j44%Qfr^D!A7@h$8'
    '4oK0NC<$+i<1XcW5&k;vJxYe>_x3^VEIG<^_9tjSv?of~4zFAe(YIMyPhY>kK>i(ARMJA>QGnfc0*Z~?O)hiVsME(!9Y6i-sb|M}'
    'nbZ<0wS>`@-qM!789Nsdbtaq9XHxo1SN&8T6H$9RqITLmr{~l&b$?SdTK`9xBy!#R>d4d8r>f6Xo!<1qrm==gyU*`tl8dS2;)$NA'
    '+#emGlWS)~PEpIKQ*WtLU2-P9j7l$K($`SwYo>ap3x8&()3<t4t!327x75jFy_f9g?M!MJm0C8HH8t?FVmfv6@=97NRm@m44J%?&'
    'OR3aSCbfb}t(dBxR{gAnPHmV~$B)(1+?~E_sEjpCMh%rwGo3X(bh~yJow0jX9Xpmqt5dvt876HFl?F>+b-QXSowjYs;^W3DXpXoF'
    'D!qb9ucp$gr)AT-Zm(^k(|0WWeyQqHT%h`FS1*&hiOSu?<knNU^*8F>+Yj7sI7sJq&Z-l~dT4cqtCGp8p|Wb2tPNDwhUuOgrMEW{'
    'bXJ?E6W!5SV5fddojqOe-rRb7{T^2@om=z1S98Mc&Ms%W9Pkuk;@RnunY_lCOsH*HlERE^q@qloB4;vcIc;24F4T5TY@9Bi$=Wz7'
    'zk{d$u^0?OFg)E6wH%21yZX46LdEY3)h+9ke%l?Dce_)mfP=pju*l`>Y`QTb(2g*8u0ZO5;JIW0Zm$TQOD=w4&l0&5;uj7skt-~~'
    'ea*phg$LMP1<!>CxCS<OE@gm?Rq$M@0Gp%Wxzyqt9PmaHU?UQ|yodmsiQu^+18f+A=h6n)6a>$u3n2Ih&lMFwxDS#Gf*^~D?>fm|'
    'Y(!cj8If)UW8-L4urivZI}IF;!H9GiBccO{?_##ZhE85A7Za!XD@;lQ*Ip{C$A+byWx)kkB8G@1;(}c((#d;?i;18al8!7QzDr6Z'
    '`1~D+MEI{y6+$FtfgVUhy<lBJOoVAYVqy}R1#gGRhCvPta$%4MgM1jki*d<97_5Rp5e$l@UU{bk{`wbW-3EWHhCvw&%3)9e1K5k)'
    'B_;m%k!&rHvKoucF+y5QW=D_J%7$5Oy+9ahE=cBtGbE-hUpPA+NJ9IX*Tj!AsQWj}?@D5HVexN~R|BMYEmYXadq;+by_cjQo8=8s'
    '(MwWTH4<h$NV<zeHNnfXP*gKXxf@lrTGgyZf2QHw?w5Bnh8)U}Gh@hmAcN5brBjA$DQ~7QWm~ASEi+{eDEfU(?3kR1FQDQJnD}BU'
    'zIZ0S^nn7tD65&Sd}q`3P0YGxYF+cpx>gkZAWRYww>U>Q_o{ro_fVPHKu{ZqnGNmSD_k^}l6zIY>4u!y+)iz7XEyJnHt(C+e1LnU'
    'l0?Lh8JL7sRKhAIp_ED}ok=KrpypmxZk%>9n_8(&t<0u&YE%2nCL{MsBY}!eCb5`GEM^kRsKm0F#EJ(I+^eds*bOJM?Etmy02dW0'
    'npz8A=|roKg0J+Fh%_iv)llg*O!@{YeZx%prU%jRl|d4bJl4*nR8T1uOiDGCQazJW^B@Mkij_q0ifkr%4VAoRCb{}S9DEfoR@ba1'
    '9-aK(DypAJY@mwjT}LmiIlt!bs=-exv0+w|2qfj^^Ud5b=!D~^Tdr+=bL&j<IwrY}O0JtpuKy?n6h12ZBwZ4z7ZuetI?hsKV$F2a'
    'ZOu9)ty2-T|NbyslGKR(F-#yg!A14A`SCk2&F@kYcZ4baF-*N9PAP_stNB<Tg0eUxz%j;BxVXaWIzS4MqY^^umqP3|Fq!ZIMvx{#'
    'RB<g2c60)AX@i}!Ep;h^5y)U&T0&9nI}DPFT?HlRMNuT%E>)L`2p4!<`|1@%q=hO>LdpC7id?q{kx~g&mz+?GmYOWOo}`O<)oD8U'
    'iy1n337|D6aKG_aW^0HDuYV@GBuku5tP9c^xvbV}muNk<qSogw(fa%qw;tl>iqpB0*6WsNy>vybFI=MaMJsN-!l(#9=So^1wM6S>'
    'D{6g-SnEq9L~;w}*A|H6DqibK+M*|-2?LLGB37;(;{FmTKA&>Ga#t^LI0kWGgYzR1$rSLSR3cV@MBuA05DIG?;G|+mu<?A`f>W_p'
    ')Y~~h;9a~l4T+DN1|lg-Qjj*Xh4(j|KmE0P-=5-pSm&=^|M2SH-W&h=AKt#exeeX@<x8cUdlCF~&ozGkwHMK^pMCY-x2_1BS-Aq('
    '@QTXSC(5f<Zxy`aYCwLj9v@g0@9hQ3;v8O)5Irdu_^y5r^LTxcmoapspU=<r`(6)2zYM&a7%HEqx|XZXOL{HxwdLrq9f4k3_fDVr'
    ';PP9w=^y^=+WeJof+X|beQW-W3wNjADgzIHczbkj9nn7j(&-Q1c;mw>e+}OJ;q4diPQNsN`YPwa`-itrLH8Z=$w|(Im{s-JNlQOz'
    'AF=fc31n5AC$D4JY~vaR$L*(3(elCg8=zd|T#S5=KjpmozH{&AqwqX_2*iJe?`vr;-q*5q>u2Fads}gRd)sH>4Q)hmLpwpf3ldCv'
    'e4L=GRY3~30a(Ky<ooV$S&JdZ8q#cYAa7+Hklqb_mN+jc=#9iVKt09#J~1%gtaro0%8`FdglWtE_QtlR1C6HLb*-%Yh~=aMZDYWj'
    'w)U3RElurh@D1AEuxe9l9nsXjAH|@3&J(<U74)hi>tGyoqAI{SO9R<)tBqA~P8rbaiSx(+KcGgRRYKP&PQ?%7pl+XY#z7ezxP-so'
    '*rRKP*UYln3pX%gu3SHWJDI;lJDIzYy3<EqIKtU0%tU67%4VT?-YMmo5_mBL_^mmmIkO*K?x05ISeCK9@ahQ9Q|~$J%T{EMhEl#5'
    'c~=*GF7j;Tm}4UKhMv|nj4EdFh|{W5s*BP~;pf9A<WuF-TSiqhzR7F6nlm;?<Et2aHHEL9+B1FhX0*Gl-HorN@x9Ojy69}t*a&y)'
    '^35G{xrMK9U{-CQR&AJBwP_}I^G)d|GAw!*HX8mu=U6fp<tm#fpQ?jyB~^bWRT$#V?K->56?4t>rU_J#U-bGxrg#HYykVwz(@Z{B'
    'K@6xs`95bYJ67h}GeJz5p{?v%Uj?9_^BKID!i%Rert5C>xLfzQ@nRY$7PW!RZE<((hh!gIifngkk9+tSjUQ+5rz!mDSzXjv2J}vO'
    'Ad@Jc!9I~-%C(<_Nn-xL_TB})jq=PFo*8N6u_ap<%a-r=n|!~=aV{pl#le>l*>Ns7agFVSl*Bf&odgOr-7c-dEj9$~0H;xaHcCs0'
    '*>Z|Gq!4Im(=K~DW62&NydUZB!y$Bci(|42h12af&pXm+WRGNpUiR$o_kr_jG@ARo@AE#F|MP!hc;NUGEAlYRQz7Uwy&&DHsrFZI'
    'fBAL?wTYz~8LIK!+TS$&s)@e6i>4YK)SloroTK*mEqSZ@bW(vTg2;Qw9z{>cpIaAXFr+<XHT#F#Vio&`+hSGwhucQN{%K#u{^9oe'
    'v+SStkY)A{*n58q`v?DP*gu`1>8S*cWwM<NXt9Kgct*(ElBKrvYR~P`-qRp7>2l&Go=U`D-Y#19ROIb}EgA7skq7Zqvi=57Mg5nz'
    'mzF&hMY|%Pg(H3{iXfg!&fnmvXgEts7tr>QA=@L~6e;;!a-}7L7nrxIFC<^m_DJwrM9EmEyp!xybaMKA83~1V4^l%i(KQtMv8$px'
    'WnSO<Dpye~srSc7+8+MS7t2XfDIfn|>>9v3Z%jlqEIhf)GOL3}{(20FO3sidcN-F7q8+gz5si$D*RM`|f8ouEtIr-=c;W1|Gmmhl'
    'g~+HdZzep18BN^MC}i;R@ZyhtI001<#k-9HCWWVtx%$+1KYabC+)oQrCqA5h=;KpkIjyzE>d^|Z$?($$;ZUL@T%Gu-o8M;oxrGbg'
    '=6<?5arW9vQwu+P(!2#O<W^`}2)Fj{!=){-ocx~ae(T9&SiA`S%LyXc>Vs!UyoW5PJ#f(;WKeq$o!H*KDsD3ELulE(eM2BheAnQe'
    'oY)Yp!G{P=XaoyR7EkXA$)NHokY;YLupsyHRZ_wOsS+kR;FP+A5V8X6OM<&wUC98nFsEq9yh0%n9qoW8Tt$A|=dt@fK6&ce`SWO)'
    'Ts!~jwKtwvc<}oRW0tEwdGhL$uW((=h@-;nZN@M}KEsET9u`nP-nh^vWOQ}{uTz8BJZLt9|A&V;^}}}~<sy05lFA3fBu5CUh<;ya'
    'Q%JviLE#2Bq2LkJJ@i;x$KXFcY!uNmG<5JDFB3+EAH$3P*~>oUyW8)<5`&=B=MYp<g?HfdG4Yd|PdA@xex}tPlRHMvC#P9Avgs8}'
    'dWAiGjXk+)Of_$ao2)!teX9DI^>#zfnA{l|Gg)?WolRyXosr4bbVp?7RIl|uXQW{=^<<TG(`1KJqh~c~j3$lMWHFj7>!?FhfYuoq'
    'jgi$9Fq#6}L5F4?S_fOOnp{ScYb$qXik+N6ryN&475@2rWFlt|z%^>(SWU)^Cd0auE^53y%xc<cP5Yt@e&fRz->wU(Q(-?>Wz?0+'
    'eqM%it+@?_6g~F8c`Ns|4Vm@kcA!~_3vADuJ7D+i&;&N(5$y)zv5*aqnE76V`j5BQEVIi8J;u4)E;o0<S$d!ug60r31JDc-;{E_6'
    '3Ab?n@z%E;x?*C$PVm3sWy9tFpFnnZ4$9X0TiD%nQl*1h!&2)RYW+p+<q~@PPP+SRG_~GA^>}iR8*Dm<E?=N+@UbCb9cKuR-TiDj'
    'z^00sq+&LyoJlITCso?x)`)FaI%%zgs%EJghN`)^>2eRf^LF}<UYe?LP<@ak8T)jswPK2J#FkkioK!TQE@8!OsZ(jwB`7I!16mCr'
    'rpcZcBCQ>4=0+xSBb!;vWY*d<>+Pux4ysXfz6}m)BTLmWRNZBqHnr1T-9UIi)j6m;Arl-j!z*lrLz`z&xD&J|acinAZK?!Pvnya7'
    'Jm;QgBUi*2?XlGkYMtm@+vz**bWjIaYJi~zd@Sg}o3NliBf>*F@aq_~HxfK4_h2UPbx`#zwS}R!ylei=(O(^<_jc3N76<jUKf{(5'
    'vT()-cfK4RXkzFLIt^t-K3%FCpc}Hv@k3YnT>{r6oTJ5k4k_%DCcu8hC>e%W2W7j3^P_KJB5<=(6seRtL+mP79w&v9X}kp#jd%bO'
    'OJRzVgLtxuJQ!PY|I|R&)Xbf`xz=4nMB3&JxIg4macV-CNKJ@^YvEL_a4+P!1BWy{ukyhu1o#kMgSULde;&X+%0UYHwfSMpqb$fq'
    '0V5{nQCxW8<!i5ezdEI@(Wo=m5gt4U%7RoQkEy5}b%dyh^dL7mhc+DT?H__F&n|Mvd|+S%)%iAuA&)FH;8->vM*KQZD!HFe3qxdo'
    'F2Q#T(~<}8iy$S*FctXVeNRcIR(cCC{|TmmPcR|*&Rr}QrCBC2%0yO~$|zG=W%`UV9i>^OFsc-XD$S{lVzn8JHp8LK;x;}}b)w2r'
    'H7P$$oub&79PW>f$#LGgl~!%F)IS0rlYP$)PRSj`o4KO^ZN!PT<82OA!WCUKtIKrgGA*@>ggiXT85uRPc6==xX=EaeY-HX{WS&zW'
    'J+Wnc3lD0U(`R3oVfy^*Bo>*qs1mC8LSFYA7617S1Ex=OsOn#+pz~@j;?u*lv5rlzXVUAxq*e7_F6!{`D3?b6#W29j-oiEYaoF1%'
    's~a%lQk=4WgX~gfM17U)QWeQ9zk?ACB<Ulg6doD%dwhAOpb0A!lF57$L2+-TrN%Z4I|4l=y_4u7MPoQXnj9$fe2QFiDpb<(O`B`Z'
    '^S6H|Ax<igl4X0jqj@d==G*wu=W|b-3SBO$<+^N~OQT4oyppm`xd?M1jU!b{dN%?p`KumN@~*q0L{C22|C9F~9n1zJX<i4fZav{4'
    '?E@fMn^9%9!WShBKcMyI0b!u;@u;xtD6oe4;KR%w&>MG96nK#XoF8#&xn$g;`Nx0?BRv5Xek9|7B1>6O5q%jen2xjehW{tV!}p`d'
    'M(D)isWiK~!XlrKPPWRQ8a&=;+2mAfPL=_)OCe(@v_}@rsf%8%d$|rN+u4jJ+lJ3-a#>9YqbZq6oob)ctmTHAAq(gi;wCfbl!_^{'
    'T~}=h`9KMPv$pXzR&QkVMq9e=h(o_-1uw-5rDrS8EaRqd|59chVY925>}q@Zx;bk7O07Wd8F9z(Ad*mnG<M5ZVnZVkHdMmwZ6lgB'
    '{Kyz0hVUIJl8o|L78-HF_~><yk0ATG7rW^l-+dWyj2)#Yr6?)Dc+*OZeVK2jv7bF7rACMEp776$1T_*U4$PUskP41S5Xlj)7Y@6^'
    'AU=sW=7wEV@8BVRNzvDT_&{&J`90i|B!dheWHSS^r5g_E!iTt75bZ&tp6m;VL{y9`Eg5tFK6C%@o%~4?pxb|&@Am1&v+K{SXVa^h'
    '^lCP}j!Ca`q&L_#jZAvOWY0v*$rx_ILeiQ>XKEHQYIZVI(g#Y7Qy=34p0qT4pw>@DJ)30HpHDcKz#7*w#<kO#bH-boy6B1g@qAX7'
    '#ptrEchBjJ*F!Ls_76)WrrnIAf%_wU?K-)1PoBs9^Fau2|JUv}F0qYN&lmQ4iBG0R8YAJOKZ>Xc2IL|MD0K$qD*B@;z!jvquUx&#'
    'F|@1T`=qh_QBpB4lWdK6zvv+MlP}v(>WWCwcu=5`6i~N@ZHys}qX3Az{iC0}{?Y5F_oVn}jj#U0!h=8gc;d(AA0W^(^zVy6!4M<f'
    '!;RwbY};lGU#=e>7L>$$U^4l81XP9@g5vZ`o=$QeQ8dB{K1FZ<QQ%#IgX4Y4LFU7FngN6C2fVHroXY1&s+g8vP%l&Y)RC+@i~FP1'
    'S!l}1U^E#H4J=QDkB8Gq8y%V&*roM&E3a=_2WU__D_|ve3|5uOs8X#D(5h62s?xnB9alc5szB@?35+UXPL;HBGEsSk;AQfwQL?P2'
    'v<2hKHK%ssf)W=4gC%gel2qU+5HV!OV_m91=ezlYo8XkJAz7DxmGee_<@3e_IIp}bZk6*UeC6{d1voEx^9e5i^D_}uO$b7#Fv-vo'
    '#VyIvQmE+6X_A0KU8ihEgNfX6v@_JCSQ9D;Y~j6hQbOOUL4r0^_`W7UR(!UEXbbTXwo-c;CHA63Wk&<1yrha45IDgY!rg^I^v)zg'
    'SGSc(oG;9z^byh(Qh>`&&aek|0M5LZuX<N&R+*Tj_E{Sc?jV#^mnv?K!0uAz%|pCpR=8)AB6>ErNL)ePDpy^9b3Ij<uCv{}rqTbD'
    'zTZPYwI$%xr%4z7rC?pRid->9<cbOFkbZmWE}@W6N0{gBt#H(6hQeyX_~XNp*HvTG@<GfW|6pPKp;0v-!uj~v@v9G?<EK$GC`{&U'
    '(3rU9qo+^7f3MXTDHjDP?B<@4{$=?}t`Nvc9~>QVg&Z9mI6Am*pG(1MnY~D-9X9ukm^&Kx^T#<?!-q@JMD0Ey%<3rUxpG41qp&IW'
    '%2J9_&JixfNRN4c{|I-~p8i9F1Bj^pc0L-lC#B7pEz+7%;0dKLA=>wMpxHrqGMbLTRfjfg+1%6tC_wXW!ky;iQo2!qZCl$K%)1D8'
    ';*(1y00v?G{fOb6pZ$@l0Sf*|eTNBsnmXEDa+IY{4j=6AAL3OIuYU0moLt9g<NYIUBJDdy_wDO9yCV5@+=CRY3>~=>N~s(e*zZzw'
    'phZ_GwA~{;!*`j7;HdwKdE9A#k7(4pd6IB1jXLt8fEjI6^6oExnP)CJ;1tc{@cnUUo*>-LvSFnNuqfCX4--=P@gmi!6qKMy<f3*)'
    '#ZK%Q-@`^_F;Q9esGJwmZGGntojb%9)-Z)N_QFl}+*(WD2kOXYZ)FooXA(-Ms^|@E_Jpl;)Ye5JF0>AxH)ODe9LA7i)3e5E##qf7'
    'H!{YJcH=FVve;S^Q){vt+AU4<Q7IGM<K5Pdv)yO9*~}^?v&x=XeW8)3;<ZO@wKN7k(srhHyWP-fX>vvy*vJefGJ}oGVIp(vk-3(7'
    'ry+jwUdCXwY<5P+O&(yPvn`F@rFlc*#Ql%oZ|%5P<uoKtr#oYkrw-pBiI^Hr%WL|K!t`-xk?KZ`QxocOwN>uWWQxC&oN5QjM!?fL'
    '!l{4Gq%_bE{VI5%%OzAy^-Xn7mrajM@1x@y9I8gQ3dyRn8CAAJWfZ>WFsdAfDtA6PhfOY;NiLcidG&#pAGqA-NN%^(!|6O4A<q!!'
    'P-P(fGnG-Nvg%Amoyn@RXVlq10Jxd^ql-5qoivltWX@^8*I3eoGwSTmKUBv!sM^Vq)Aygc-*(T1$mwmbM^969!6r7jb|$&@OPZ?v'
    'Vi=~uw-W2aZ!N^$$*Yg!K7OsxLK~xjwouueD*N@?#O4IqKPHgevb2HN7mR`U6v)(gKVcAItGnEiJ4k1Vu;11I`zfT{2304yy~+dZ'
    '6(E=b@IT?qI`=V@fzbvc9XLWd`tRMg`7DOm?s%s@EP0&z2)@1l8~T?v|MuRInl>ZFOE$sQa)lij=swbO0HURQ0Vs&ayHuP6?Cl>O'
    '?l$-L9ySAR+5A1iOV}m{N1P93+w&k*Vpn=F+(K^~$dpmuu!_)~7(6j(8C)dD@HlR`PE<`)ja6CYXQ?w3n^MgE(J94K9k1?uc_&-Z'
    '#8fn0E^$<}IOCH~SDmV2<MWyLe0zN1Sp5gwsP14B3z@`1+lV8ve4ZPUVULGRR?KNquPZTi(&vya8TWX@7sH@FpVZdoVn2xInzxAc'
    '(AH#g?c2FTZIP^(kP6fNCx#%e#4!M#VP8@Eh~?cCQeit2Zs6XyW`+IKn&KxpkT8h~%LVFhgG9TuLo8g<Nse_AWrT?Y5Shp&j0}Aj'
    'p0c6@5Gb*qLO)33HamuOV2u>`7EM?<b`(2Ca@{eE_a}mHtwP3iL&7C1F5TI74vOs%g~cxX4sqvkg|6S<KhS@4$h^^2w7d(6JEEwd'
    'lxK(Ap<{v7_Az%Qbae5#a%<0I-K62<y+11d1M;%{okoYFL~57f!2W?jbH5RHDG*d;*as*j_W-3pw^`4>bX>|4+KysuJ|&%qe@AM~'
    ')yKYn_2f_Yq%@wxU0Mi(b@vSPb@v?@9)gM(p1~s<IXZ%F|Cp%qk*hGs8+TXI>XN(bMtpt@^AMCwZ@JieaXVeze0jSgy&X9Rfb8-C'
    'A!sN6`rv^9@LBc(+Yrj(9zX%Oo_(Bx=!vua2uAw_Pn_**o(dE{gb|()=qh)^HG%*758Nm(uVTv^nDPd;d<#>)g)MKMDQ~v)p1AY)'
    'oeaDsdvviQqL|*c-BbIkk3KX?Z|kyeJIrpokJ)ygecJ;7&_Klgh_M}?jc=c$I#&8TWS;T57Yimaw>&@~U0g8DB*VE8CpP=I7cIXx'
    '>h{cC1(}BmGW$|8o2oNgt25gRGxxQ*@I4>@@lSvH6Za4m=p_#f9s!;x^FGijS9+sdDo!azyilCxXI}YS#lP;AdwDL^h7<Qabl<}d'
    'u<9&EokeGFw5w|_$}Z|?b^XQRS@o?nbu0gbBqiGSWPc`6Z}jR!y(*xUfgvJm#XInuVSx?IZRssxm+a3sr4D#ZjZ_HH_YM1m+isF*'
    'Wk}`|c9Xh3gH+(q)8nMvu3m1=y_gh(+K_xl9nwp>P$;D?UnKL9cSq_f;-#Fxoh0|(6r4pWegX*r^e4mt*Olyrxl8+!I!W<0iFn#H'
    't30c~{UdGF{*k$gHzDgQj(~jk2v7v)O$yxq#NMNH^p8`}UIO|142azS0S#2_HJ|o`W6e$^)uVVG4`ep~61M-7V5*`Z>~kJS9v_ZH'
    'kUV5wLnT!66PPDri;Pd%p`N2=3-YgnWQyl3++K74q5gr9o`c;&2}|DPjyOdA86sN>ezve<eDdA^PhV&L0KSLx^&jjX>F*m>2o@+m'
    'i6A>VW+gcr@6hi7L06A#17}GETT;iA)UhR-nUc+H$(EUtEx_`S&gjzZx=dP|W$m%atfP#&;PNnE0tRuKL*<YcN}-kzsvA<^^TV^I'
    ')19X}tsS=d@89mAO0MW*SbY|w&tmntj6T<{&$omE7}QPCR>UL}O;PrQwQNESlfa2tdqVxiZL<lR?J-T3aHlfHq0Debr_V+gSvLC`'
    'dyzJSEp$p}9pEfJaWG&$JJ(hMRV`|n!rF^FW(!;F*{x%oJ(;om`q!OVhpwNeV9#Nw9EdIhW+j<XCbP<PMw!kkGiQ{U){(RKpShpS'
    'u41yQF6iEjel2<~`xZu-$xj0^scE3`Z$AylI#-2P`{BF5SI{Y=kiu&07{axN@mrf@VgZV-$sbFYgp$0YoKulyK91L$3_%Q$U0RXI'
    '3-d1wI!PqbbNxreP4eK6B^JLW1m$O9(_oDS?i_xJIO2|4kKkU0&EX~pZVyA?_<VDbfO?COJo9Z3OyCUt5J`Tp#MS$w`)W9mE}hlC'
    '^7{Mq=;?;6dhOh`HJjYljND^jH{ULx=13&2dG((!mboXz{2I5a`eTrNZEbBv^>SH_gkTtQ_zfR9Fmk6EO3U*l3m+ChHi(nn0nHW6'
    '!<jCC<2<lw5WeP@pm`A*0M+m$qQt%t9xAsoXZdwWa`hF~iWy{aE0V=mDy#W&W^82(Q`y2+w#`(w0k{Udadty49i7KXwRT$rqc5d9'
    'b^zEG3A3?YsIrlma(eHny|!jHv1%r<YP#;tw%6J&uVdHmm|4GLEPd>br?TliUxSQU6)*hUg)DYW8|aKp4ysmCNGl^OBdj`|QK#FL'
    '8P<Co%3>kTN@q5|&}++Jb2l=%8|_&&7mc%7&D=^_(}JLQX%1bQrPis|p7_S`Z%nRX)%gx}zEh){P>ri5cY#NY#3IudDJ;_9#qBA='
    'W1WWBiF?NHVGRY0p@20M%@~T_(<cC$Z{7I1$s=rJ@l0efAo*IxTdc8j`aD4Km3$hCMP_}zsKUczU78pkssB!BN@G0nPF@bz{vw`e'
    'Oz{K3yAr@lCiW<K`Q@cOQ=BNqO9=#g4H`hSLl-z^Ya)cyRuQC!Cr@i_?UZrnlzD-vUNO(DmzT<s=#2;t>a(M~Z1w68ky1MCj&d*I'
    'TZepzX#P9Q7aAuIQb$(=)X_r%>*#y&e4kkE0PeLmLEmdbDxLZNg=PVotC*)suAurE!_8wb_Q!FLs&~y7Z-+$2V?yQA-(f5CJvR`~'
    '{4ba%`hdzX|C<C3?;k-z<gJhp{<Xq~K~}uYd-uQ@oyn*&E%*m&&3G1a#}_b>1+=cvb_cB~v5?LP9l(nU#tS^~q6?*OR=!qA>$2>+'
    'T1(vrk<pW+Gb(1RVN&~S+2q~NR8HntQ)yiW6l8NBomJ&Cs(f3oZMQ>JCFouVG?8Z;hIM+wLk;tpIX3<I#B+(PaXn*PKfTj#Y-Eis'
    'jIrf%yWO~rHnq<hJM5X;>7Bb~Gj{=-Y8vk~@v)wT@pz~FtEo+a)TAL|M~aj!QFR2v8t}e9AiFL_3~iFkT$4(J=SF>CAF_9JNJE3X'
    '_EI4x2I~Wrrx&ab#I8PY{g~ivP7#<;i)=~nwMy8Xt!mNlQe<4dK&O=d@@o)|%)LdVY?wGDINsm;OP7#)>4D##Nxnt`xGYFuIVWk!'
    'u1xQpiX^atlfa}O4~GPfVn@R=2}}ivq~P`xNnmnFh9q#_Dt);ikc^e07xf}Gf|S5w=6qcMA4eR@GR1sTQ=~8)B8-3%&BEnD`dvaz'
    'VQX;lzMg-a#P9If{EfUfVA%}e^$Yw5=Em8znc;4X@u(U!uW%wK@0c)ceC{)CxDvbh+T6XPW-}+)mmB+NLOB7=6VQAq_!y9T0h|Tq'
    'KMIr4Ni4wZgJv$5L39GoDbb1k6Zbk4mJps#VwPI&OZXfPnYm(`lB#z-2@{l+cPvE5vC&yfbQT+(%S7keqx0G5QYO089$juxI+f9E'
    'Tp1HrHmfXi=9D>9nZn$X!KgB<w@;<NVt)1T%ZDARjc6_^WK@L?Rk1TC7ecX_&fI+X%ywp??`de8Bu16Q&suNBzgT;I%MZ7_oA#T$'
    'U**xNOoys7h)q6F$63DNjENs3xr=wkC7mufRlvp-GI52rZ@g>zP3NyV>9|6BT*p}52k}W(lGC^+8?4$F%B<h8r<c)b<x`vJxXQ6Q'
    'Cn(YdjJ|-?moxhEsotsG4*e|xCK%z{^QMMjT|)BX4f6%X9#YkMrlkJjPJ2lkThhUlbkN(m<z4jd+h<F<>;-%1ul39p^ne#57tQwh'
    '+#em8?<_4Ft9R&&&}oYqees;W6zTH$j6R>$mofUX=>%F|Hm7gAo``AUuSa64@|C`8xi}hkjE@HgIsck4AIb$XkaNLTatz77;+#u>'
    '=3BZPt{VtUjNB7ISUwQq)m+ojKX){j6r#Bb-lc~I{hvI8z7c}DXmEQ+8vwje?R9>*KIR$19(G<d#&B2*RpOR`(V?!NE6eY=@+sQ>'
    '6Bt+{7*Eg}5~_8^CZ0|_mB_~CGqL%$o%YyD%dJjBDr?AQ4B0lB-H>nFHft!dG&xgp9jZj9r<5J5%3@Smw*IN6scJfZBdyAEsA`<x'
    'Im_YxXm!rT3R}ip?k$Wu=krAZ57oL<nlH?9d|4<+P}R!+8mbz;L-T)`BBl(Wh<VM!;Q)oFBqpW6O3<>do%B~YW{}F8Np2$7EXS_j'
    '{5_`q74C7BV{)n>;a3&Rlr+WztAZh`8sk(~wxls0>Ndu8!KrjBjB%+u$dgnBC5-W}q<$3yRKNIM5Nr<$Ti%0=sugON#;aW|)4-74'
    'g)}Zhuo{=yNqFS3lwRdkss0o9s993V)qBKE8T5aUOpzVtG{4?EyL%2E{255`$8o`a=fPwU$*`-^cmSGRm21JB8JUQo&>gCPs<zg6'
    'Tkk8SuU5WX>7c4ntO5#RJE(kTMix{oNp)uBz-PKM6@5?oK&@G(@^A`I^SNfE>Qt@v6KG+qDvwd+P3dS=o<mjso=Uf@5++}}oTgG8'
    'RB51}G?9NxUj&NXWN?49GQ*jh$E%5O2za`4s@yBfZZCnmy*bs!m2d}Pjx!UhgXmUs4GLpz-B*OsB?kzHN=9=`glNP;NldZp0P`Qo'
    'Ky^qZ6e$ES2*gv6>c5yJXBdWwV^R4EA2U&qZLMF2Iy7PhZAjJ?8QgViu*MQTCwfSZFuk4e{t8`6#Ue;fH54+Gg?p0m1VODK@gPfO'
    '&1LQgi)=4eb;0v{hpd(A#FyQp=&n}H^ujzUC?CV|D4}g;g(tDA!yJOUW#GARUaWbuxc*ZRYbOPr^a(-oDFq3s!aWi#gqLXHup$B)'
    'H8hYkERt;@-iQV--M+x3(uUpAZOGhz80oDpka2(FeUu`-@?4hRL@(a~Ntf(H0%t!baOO3UWA(f(W!DsPQY0#the%t(&@fNs{%B>Y'
    'Gp~rRtbJKKn|JHw{@L7iOZ}`W`%0#fw+;=lmZtgCTqwX@&*at5r8bO*kKyChV|9xJp-plc;wSDOzn?YaGo0SsK9w;Y#v1Bo40Ug9'
    'rww&i;u9XHu7_f2jrd|1wx;G{>MMuN<y?-Ux0(JamKQG|{4y9SV~)!Dd@%&mCOt#)C8B;FpI%=~Tq-8&EB(YC?)d+O%bzb?u%Lv?'
    '9e<W^DgKKK7ZM2%PONYOM&4ZNN3`I3zq&BV@gqzkJ;KC%MN%B-gAoV+Cy+Q8=s(K4oPH1D;E(@(#DQ$3I7pwmmo?PR7;2sA8I#nR'
    '{_8R<rVhVOE|&;e31L9`2!qV}9O6<AQC~<(!}XuVf`IFn1%m5K4Rc8QEc8=sek)#~NaZd7Y^4rNT%11L&4dG8sYUJXMg&T>Z!^lw'
    'kNYUz5?R2YfV&D-csBz1K?!a|3~#~QS;4F_hx?<IIowMLk8-E<vYMP3O^z*=*0fJ`uoWhz!sO7jFDkHt5=;G@%6MIgsf?d5D)8{A'
    '_cZ!1%yGCh&ocGt3?2+O)LuW&d6Za3R8@0tBOZk_Zi0cO??=d5<OV%Bocu7ZNS;&dI7326cN4x5e230!7w*uNfe%BmijPIT3XUlF'
    '!sU|p<14s18#!nu8wh%r%1v_7B;<DG85KN_K6F!a0#bMcv(gyGTZJcZpFl3^#K_uv+=IFEs#G4VwpR}Na3X;=<;q^s$)&yTVbHzb'
    '!UTdOj{&DtjmcR}9;3;dQ?|U=JC(tfHZ!Ho_QDoc*+MH@IC;bxiWx)kl%6eVVM<zN4XwwUkYOY;fsD3xNMSE1w%rPH$SC}p$fy!0'
    'dp%Bak>yj*mTzUsw?cHbyqzxVpgXoZI(N~#_p-Z(ncc(o&JlY1C_VZBUGhy%1an4s_$C6zS1TTXTxEc`Ifr1EAh4ufxC!%d5MjaU'
    'C!(WDfwqWMjv4qmRjXcSAWf!%XH;D_rw4M+B)D~-U`Z@QdDVqJ6mRI8${Q2ozIiFlKsSmIql^dCJ`PWf*B!`x(~1zy;+*oJ@xCUR'
    'N#XO%f-R32BHj-&u()CUjK`JK#(R;p$g6}HG1|anB3vX&A9cs=q9jqg&kMezQ4eC52kU+ZVRwf{M|k|0*Qw-%iXh41HN24cxL0~!'
    '{6Nx2#7~PLB_cse{N5uag238Nw!e^eHtS55gEIOBw;~d@H13a9rg2&f2#6G<j%9Fvv^qmbROD$>ZAA`EwKF*t97zc)988|?ndmdk'
    'nUfEnna%{XeXPd;g=8GKu2?FYp|Wizn#y)i#b`B9V6s#iL#5d$no66aO8lmqs6K58CW$fetFhed_aqwLB;V7DB*TD+TE3(H8E1*~'
    'pUNmw{rPi*ueOa*Hd@1dS$O!3kB=QM;tSQJiJ4{6u0C@7<Huk6<igVnFMaRhQx7hTonQFYvmZZwg3mqw=%JrpJ@zeBg~%^4&Di;m'
    'PTD@X@W{f{cNU(t@u}+k-U7!qw}#sc5~sYb41xC$VK>b$5N<9SiE;GLlIDk-WkyKv&VkW%5RIlQkV!m2jZu>wr+1#($tD(Xe{^Dj'
    'WD>8yAajR9(+jRozbu9@`Oc}*uXq>@=TvEat9wwNz8HkL-zS*+PyyPjlXnq;w0x<4w8|c#H@$~4P&7thyYr-W5u!Ad5Q#Hrq-+)G'
    '=@Zh#M11(dgd=5wdsENElOLMWglk1cwJ=h;5(2@EQvF0axNDM&Xg9=2@tdr)fhNH0ReqNO{*cm73!q1xlJyY+MRmBnLQ2IfRXl96'
    '!+aJBRN*eF|0qzi4c=uw2~_;XK;s{cZEpO3^vp{OKYOw|WfZIekOz-G$y4+5r2Hu^qP5m&;3wM(8127;vHb=j&geT}9zgY@dhP(I'
    '^qnrM8#oI4ySvTbg~3l9>ba|*+i2KD-aXns+V3K_!3UbJ`I-ATn&#oK&%qJ3Ub)bHWYBz9zuEktha<wJ7X3JKp!Y6b0zKjpND>n0'
    '1!)?^WdsvY1AaIH7mQl>EPSTXnTF=c<oTqO)B8{DKYj4j!52%<uQ|8oe9gI<3#D(ad2J1p&V9GazOKWbx1HY6Z%^6>d&JLEVJDOi'
    'DZv+#&FHhIGG?hY^C_8UmCq@k4~H!hoyjTu+?|xn?~$6zrk2d4mQ3r}wOg6BTj`x$j?_Kgc{+)ql6bd;gUS*h;{30mQqVD*E@trT'
    '5A>!^y7K`2^?}bY>@J)$3HT56t%3j6Kzs@xn~6mX`#RnPA5Fxq@L^~sI71?|h45=as6KrFiECfkw~FI4F@WP!0%@>U=HtMW`GAFG'
    'kbcU~kf;isxNCoM!Lsn+x30Z3y)gFJ!ilMm{@0ry*&e?7&_fHy&wco_Q+!pth3}kNc<GT(E*x(>hns<c8r&tQgQL#&hV*oX7}t^|'
    'I+K|Ew-)+R1wWgmWuxBX<M@I(2&gG|Zi^|L27-%HXKE%uZj<~HWvf2DEqE_9j(EdltDw6jv+4zGp(L^EDjAsg4vmy8hf;X<22kRp'
    'i}Hp^3Qc(_;hnSq%OrHLqyQw`l4O67=`T*XT7iuex@BvrpF7ievOm$(C3cMjdlkOCTtRxP(bN$W$ZB>|Wb3@aj6OLZC`-gzDg-tq'
    'YIHY-D!lN+WZ|W!Io)sJneSbj`ZkoPeE!(g|M{@D{>xKS3(tLT;X4m5y!6__Yd^hu@{NTDzyI;%=>^LKH|Rc`e)Q^bRHOw>9$SjG'
    'a^tH_1kFUyen_Z4Fi%1RpFmjtzZcRmm*KW7f}V*ci+@2Zx`d}Z!$ny7g7A8OP_894(0`<Rr2puMuM6l4>4EDznQVc9`)~Zf6{RVj'
    'Q!EmyQ0;s|vQ>UI{7g8TQpTi|O*Pq5Hn1smOiJCwI(tgfW$kQAvpu23(&|(vu*qdia+yP220R@bPHo_MI)HPgo++-UiyAJP=z^xp'
    'IrjMWG3tZJc!UZB$RY1Hw;i53N*CVZ&~I{Pmrvb2n_V>~pVeeIwMlGh1(RCg&{kZ@&fzm9C2Yb)g_|ZDF$Kt>G(stpR60kMeSU+)'
    'G_g<-K>MCbvnb;}zZeE(>ZwiD^#<&1Z6356O1buuL0O+EyOe=*t#l2%hX@{mcvB!mQBaEaj>cmhoYq*ilN&~l^9Yv?k<Zgx2u4~D'
    '?U1H0^ah0b00q<`lXAgy1Z0C=nN26U7Rg#!qThqe+>^fg4uPdxlzF$04?H!$hQafaqvwTy^c|8+{T(8))@;YH=2;AcK|nX2!tEzd'
    'hGS9zrWhnf5)ncu5o^GkWtcA$Kj{%Ou*EWl{a<6kcb|RGnTO=w>SiXgL%xC(PBA2}k#lEUkGYpcv~VG#K#9js`Me&$OEgZ3U3=y9'
    'wO5}1==pDb^vono{11Nr!|BHsEZ<pp^wkB+cdtJB9A9qs<H^?-&U|nCmi_!0uhf|T2wn7dgj;Hj!fW->q0zB~!T?4sFQ|~n`V1rv'
    '*>GrR<Q`taq3(X%qe8nvfI*qli;<RWo<W(Au=E?uN59sHwPEvtk$&@05!&f~*bQ<3%uvFIr#V}Wc9KqTT&`o^4zdsD6C5LSkm48Z'
    'Oh{o9N|=NaHlcz^sF?1h6DsTpwd0{<vPG3Lyvi9FJ(+!S<CWYzKsIO3CnlfX{q$~|oXuIs<gA-ZTtA6B;}cG=KeZm#t!Hx9v+)}o'
    '@f+q-)6d2}7wcA|*PmNIEoZBmnX2Z?+w6H;=TdL`l*E!YEK*o>>}2D~J%VhsWz6Y|uFJ6K^v`d^WBORgG`xWkkc$}48Vb2T+EDlp'
    '<olYK`N#yQ6BO;zL_tlU=r0#_SfcT{`Y&%NFg+?ER5h=OqGL*@N~Y53=t@?z#;#fOC2U*u#c(_K*uI@q7mYo)NnM|ay;ZrfK8kp|'
    'T+S`OT^+-<Kab9;*U2u)DQLrSXtk(~BI@JFO9lnE&80+T10lPV69GjAHjv!1w5uU5fZJ>@hK6|+3SQl`TR}Qp<X5Z0y=)ihfBmx&'
    '(szumLoT8c;u*Wl(=fH;-A09X0C~p<KZ0QJND#{yL_OUT=0Rp^c7P!v-VoRqhljl3&Ll>eWKDG_)8`|jCf1CvnOHx*-YVyH0_eys'
    'OjQfLruA|MU173Ew$rNidA0V$k>f{B+;{xG$$B@BLOomF#FRJDWm_(5FPF2;dzt3F^sU`=cQ0MiXIJ;rRR2owzcBMEf~c6oDaN?;'
    '47_57^Kb&-`64xZ2p7fq2shc5`*`c{ZhVv&m38|t*{{ZEU?SmvZ+w$8Py`dh2byw|Ec)KWCQrvPDe_6Nsx1D-%`pM#kEJvPZ@O5g'
    '9Kk-^!Jc)vlm@Za=Q)lNUhkGSl_3xF#U&pgcrXb3-}0z1L&iwXs-&o>T?q2<UVHOr3lCY{)6vhKSUCPDKf8T$;TgVuB46E+cjqiv'
    'PI0r|f@SK%X->00#&3z(Ra|%v;s!In0a2Qd!Po~TavA8={R4e`dj2nAgUe{nAv}t^;DGTCO;^bN{t;Bf?zm_6^UPXB!W0LymP^*#'
    'GqilxB4v_Zn`Lw15g40qdKLCOMxAF@7g*#@b>xZrkKaGp!K%|{)DTl0tADh`Qa>NA9m|-MS@*Nyg|p#>Q=Bm#eq!_S&13bCw0<VT'
    'B8nE}B&X@?qE7ZsX0UO^Ok6P=SI)$h+v6(j(QBr)cHO$^zFA%E#g19s7E7IHXn*tgHz!Bz>I|FAq0U1pdHRed-Fo+|CWl+(<}6MA'
    'XQABTxzm1mL*-GyU4jY@8r)kUy1FFtt+Y*5btTx(lazIZp+7HC)?>1t*Wg_1Gkt`5B*EK?AgW|Y_*PcgBjl#{2uM)0!sjfER8GoZ'
    'fkL*Z0xjX=RbIs+C=Y;e@DfNNC|j_mHt8LQQkuQzUIKA*_*DAnKoj~+zccPhD1h?X6jCY^k);dTf2SO(U7N!EOX<6}OI6kKsUD()'
    '|GhH0D_ta)GXh##pSUf${fN6HE4T~_Kinlbh`S{BZ}@&F5z#t-4PS@UZpk#ca06VO1O@s^^2&AIydwoKzfBRH3b1R2LcdZEP<MuM'
    'JwW5`2jpM0A5i}LLGyKYwJ33aC=A#iF1q`}kGTGzl%#*Zx&EO1ukR0E>5XYS!~RR&*xPQN9_4EKMg!h*!=rHo-mduu=3~usYyRk6'
    'v&z0<EB1{PfUi1UixHXDSC1dN`t0$8gZtg?ddpM_6w*uKLsbx?n*PDniJyKv@yb=pPuz8+#~yXbVWST7B6k7zhG*`|Je1kjo!OMx'
    'n%Rz!CoU2tZ6bSuuUzd_cMvE=n%%V$6S2Fhd3M*exX?3{@SfdVuiE8YulI&_6;<cfq^;k0Uz_=5o;CO%2zSzy4{7i#V5yfZ*Li#k'
    '2}*FjJ_$+?3<JdZnzZ#?o^{*Bd}eLi>ARo4`$u_yK%_^1N5$eN!eVikY^3K7SBSgnu$cliE6n}v$bkW4>~h=cQ)q5L^Y7672Q=V2'
    'GQR^$zYxgwPGCNXT`29#t0|)N2E^e6`Z8b95H8sa(}b7J$*AHvVWFnYaChGUvx^uR=6Re1b&*Fr+dWUvB}dUm{OdfylM3_Ucy~Y9'
    '!|-I20zcUY;W0KM!|Fq?W%mMcHsnmmS@jw9E5xfIFNeIUep!8qvKMc$r`&qEk+bhClqb&DWF48M^5?^&PINug_3&OcJc9|(uy)(S'
    'D=fqnPgWK1^;zp))SZt$7j4%Sv${$~S83N(q1tL<i;}W6Or=ffr#k4|YJ225PIc8rjrC2|*|J$}>8!SNs^?9^Yle#k$J#C2iVvfb'
    'CP&!hA||<LE~@x=gJshq5fYvVBu)2?-^b$;SwrcJq4eb@AY~HDURirzEInU&uF|eAW%X5zzRIqz9>YH{#GJ~3osWzkVUo7m($44o'
    'FwdT})o$3z8oFriZ~IPq*KVkx+uk)MpXaxPQ(2p)LZ;<Yho`qqo2UCOX3&M3?S>|9lc?Cq46DqxpN*=VjjEhZeRIcaJ1%a!u$%kN'
    'L{(l_W6>oy^jLH<+(s#rTsjw3#@~j5zl~*FQ!mE^dmFwN7dBlooqm%S_h~p5UH(}trYqx~G_5WD;xio<y@vnoOQ$N~iKZ_;(=1;z'
    '{7tUoU5e7SXvud%Q(CHtck*hu_7?>?T>H!DO)~D|a;&x`GvsnE#V!9zo6;IX{Hm;mYkys_fouP<RNE>Gc~?ep%kOHHEoq_eW-43O'
    'DBmrXbKAeW29EG<HPMQZ|0GkkMk)U(Le6dZPf;>xV~ExyU-&xZ@i<+&N$jU-6}NGD5DeTt{9Jquq_DthKPpA(^+&Cu^qXX+@In#L'
    '!zU`}2!PBCko;~UeVhnB-#B$1mqc|cyj-+h-s(4k+0iNU^3#f*K#ZR!5F&L9?n;zC*CqZ&g(Jl1&E6}gnuK{(lV!1F;Bb+fl$|mh'
    '?kZm76jFKikW^SC)T>Upe}%=v^%7W-fGylgLj+F&`(1FdK;OGMVda$tetLfmWy{FibNnc{WZb&M3uhOmPNdu`D=gVJ3iDBGZ3^!t'
    'x%Sc<AN}klH|PabXlt$IRE@9?Uw`!455DF0`HxL}a^ZBFi#T$J8A!g2YX1|Uw{Q!LAoDLgt`e7`e*lq=pG31=&+uLM^bZdVdM8W|'
    '`-?F30gUEoH@H(=VNh+L`;L1?`iIekxPl1=i1Jpl%A$#`=itHTVV+CmkuE{ZO6urm?`4xKW|AwW?!2h9C%4csE%WMFR-HGa&YSL}'
    'Z#zJ5{klVamqq@8QjHw(ypS$o3?+6$*;L=Gp?bPw*09Oa<cv)@opdV67GjSrw%j_e){Rv^{7q|&Lv5S~PK?|cL$0mL8J+$@oh|J7'
    'tyA^08CBEz*^CX-y>xmlUCYfld)Qrr%&tLp*D$kd*uHC&-g$VDvoi480JIXdjrdH4$C!vE4BFr7<D7}vwoqFPome^+#!sL1tTxr5'
    'O|@=2A95~aD$J3yj$6TKQ?F|=m4*}Ix-{-Ptxe@qfi9J38zRVeB9sluq0%fY8GlXCD=#Ml%HHL*;{15wai7w_0pO{DV5vSbRqwy('
    'V<+JYsO7<|Xqf&xh^1@iUtM_6A_kiRWs4VG>K!ys`mhMNRNce<1AX04#rj~sPs+!I6=kq5NaDBe9zD=|7dpzzFbaAwcf#9=qbH79'
    'j!ur8K6>gXr$uppbaK&!Ft(~~rmF4oQF_-Qd({A4GT@BRu@RX}1gCGzM&z;)g-k@DJ))S6sAM84?GaTL*$2u9NE1nAG^y6~IZf8_'
    'vXyRp!sEQV6Z>kkEPHVj7m8e+cGz9im4_393EnWkY5FN2p9I+ORqJb<G`wm%vvA?W!gqeM@Y2&fW$U#!C$CPPzxwEN*UmiRBJVKw'
    '_uSQXPG%kz3MYi3_b@on+wU&ofEaXqY?*(-r8I6}%|ZM2!)5#w-a#Jkz4b&^SY;ZcOtUL9Y`8;dyu#Oibf^;Ei;TOj!1OVHy{9SQ'
    'rdEBT-lw_g;7A^NqCq~*Hgg`#NBJ_LcFf8r_pk8e()>QTo`WO&)4RCp)BA0tVNrpFYrT(f<<rB3kdhnD2jx3P*KuFk?>w;2dv^<G'
    'AO7fd3x5{~UUvZyK-1IL&VK8o3r}5pV|?M1?ZelsSHFE8L4IB)0^H%h!5wD!y~ANRF@KN0Cf)JuW7u!ikpTePJMmy@U6?{R9Z}%L'
    'm*9-$-mEC-g+s{8L<R_Y-9$A9lOnLj>yzyiWHkqH2L~cZ5@Eq0fJcaQEn-zY%Ud;xGXI>1*1nG1Bx!`$ZNlqdND&G}T8>N2sWVVN'
    '4M4zPoAX-D?<C5i{{Y$VP!-7|%>^spSDJq!S*!NoAe2)&I)dQF{~Nl>A&jpI!l@_58MTqFXr;^B9O|u{a-xnL@05uCi0jLyzhFLl'
    '_{?F4s&LtQ>)o*a`J)b1@n<9-#o_*D!V7sd;k8XswK3$|G0IwFs1$IM`g8#QFE+VQ_b$ZzRt67(<(^0VbmE1ah*-TCSErzqXt3>s'
    'yXJZ>XBMOdy5?mb*Emon0&U+$H0SgFwozh;5Gt1wsB$@U%zG8LcMat4$>aL)@BAt0fEI8O=6;?R*xeDIg67@jYK2QT)MFm*=jBxI'
    'ASa>*Mpnw|mD|ih=e!s5)cYDZKEOt#FcB%%$QSN7yYI|Cdqe>nQN~1+*&`}A9YU>}EFIf|GQZLobsAsXhE?axsB@;$r=o26^TxdM'
    'F+Yr%GETQUjGOFg6Jy+D)&Fw$Tf2YRby77Zp9mWddrHNvWYi{_GW}sjZ9+Zutr|mZsr>DDJ=aPnhF1Q!P-vye23KK~Bm6^fB@5Ge'
    'RNTl_Pz|zlHyRzOxaMq`C(F?oCaKl>?T9%dwcx4clV*WTs-m2rh`kRz?2en&XRid&8T}}<l5+00|NDAR0O_#|t{t{2s2+?NS?5il'
    'Q>7g-K4t5oR#i1gZ@+5mKuJADrDVri3q9{{p-#LvqsDDGxsz%BRXR^*5tl+p^Jy|@cfc$D7P{HMO`A=ziEL~!6I*PLEw#uWiGW=n'
    'IPrkxfm4T_aY@`7^*p6zshAlm29Q)GOiIaghJ&hMsRo8>n4>nY>~e&s%jtQ&73*9^i(w=h+qk<lOQOQeHzdsyl*S?4>ovI7Q2t)y'
    'k}dMb)B)JX0LItDZMm0|A=2d$HCSUSsEqA_d%1_ps=8e|p6Iut%iiVaEuoi6Nzi2lGq<{<R@~Kjb8K#^Xd+&QcVcCn$_!-_58@)#'
    'Q;zyDg7H1Zt!-Q(I=p2D@ncv!E?s7@lg9=MPz7YC<oG1Fz4^V5UjH#~bS=E}$W_Z2L<wL02YyY;D57<}`ajN`!%@;0CutFFVU8ea'
    '1J)lD522Oy2bZ9)fM@jcW0<Y{{DyNI=yknxUq9WukKXrndhK0~yn{joLhld-iSI2Z>P>5KYauSOcW`uI1aTU=s}H*S??#za^+EA9'
    '{tH}DFMmZ&jn+aswNVpECzC9jpvGv;M9o;unFgd{q%i6ftCm%#&#2R_+igAH-)-IQsoy*N*w*VIm@Z|J!s1h4p!$>`v^LDeADp8O'
    '1sE6g#D52ULO7xY9Z}FOL?t_dPUl&HN(>X_*Lt~X<sI07Ja8t0WO)rzOsvo)xb>uXWKnj66fwWt6e7$&sR8GoFmA@9Iz?C78T^%o'
    '`cOcG@hnB6w<Vbq3|KGE^BN@*F~JB`inJ@RR!5_FSK_rdo&e0_nC0qEp1k_x)WVM^I{5nRC@XN`jURsW*m<5~0%p!e^F<s6p;mGN'
    'J&gN+8m|kA+7VbffWqMdC53l-4e#!~r}tq0D)Z|SE;VG`negZUH(<!pH$A!f7F2t&%r?Rn)i6ahY*8IkRA(=0u;(>iChXbGV|s@+'
    '<4P9dVo&!qaUY;nsSZ`;yef)SCCsQ2to3Y0C6iG(J>pQ+v#MJe)va@?mMd9#e)gSHReru0j)k}5&sMYXMKke5Qxsjj%^q)>(VKWH'
    '`K_4JdO3DU9$TO6rwsNbEC^ZA=0As2*rqxd$LMPFqn}!1m^j=fnnCw?*|@lw<u26A6nu|DC8i5}Mg0+Jy=03_%F*G|zd*JQ*LZA6'
    'HX@Vzqa!kH8Rv`67ukxOg3DB>!Oj|T8AGnEW7beIrz*WpVtLg}M5bSOIrZt|GG3W!4?=9W-@Mosh!f&r@2^U>u`WQ_J5lUdI*V1D'
    'KPvLeg$Gi&hGbAAuXPu9PIVw?=?YjqDMkvm8o2$nf%f;^eu(TOC84a|NVAOFB7hk&ByX1%+5w)jDFiC+@Gy5jZ&*s?iw1<Bz2XDG'
    'PlptK_DT#ikUJIbYV=v|tCb=sPnA?!<!+^wTA{RtLhs~R8oSa&AbgaIGZb<&XYp2@=@2q~%kU03Z`ktlCSoS#P)JP(q7^|)q69Zp'
    'BVP;^ktZF;+!aypCBnmackDJoB3D0X<$8GyZ!=8*3FZGns<I33yE#Rf57Mnvl%qg;CGu*iz;a-^o$lI0-@cc=t()%YcdXrqWK)Oq'
    'z2paVFCsGmABExSE=S1c>g`D}*CS_(OU6yu(syPCr)Z4AjjiJ@cPiu6f|m;}7SX2d^tMj=mK~1Loo<~zQlw6NQ_vb7M=CrD)Vo6V'
    'nFkNu*?-g=0TNze9v(3t7&52IJied%VXtQiclh5$?mIX-e5WYS86jzb;@VT|@B+#q<c<g>u~BxSO9{ma5BA&xK5-X?UIQ$JK&r$@'
    '{{WvINbzQb2riHlz?R@&BMDET4d-nMKbpyF<RYOB-Hi(-1*^_rfVe7aMxEu1OFW%-D$m+$E49ZJvT>D6T;<g8bgezEW-MghkN`xU'
    ')*W_3!I<2clsc}wQdD~WzH|3Y*Rw^NW{NgVmRX~}xBlYrFYkTpUfR@Y-@Jp~{k7T6UmK&GhUAHFj(^j7#BL~peX~vvoEoqv6^<#F'
    'U58zrWivuPHqZ-=QxocOwUu;evYgRz6L*f^IWaIkVC}F+=kld%n~pcRCsC(5dQ$tyH(<BW@ldoIZfl-P-{;Wmf6oxVNJ6QWFiaEW'
    '&8+600e6Tk$G4o=dVK5TrWey~JwM8tOWw(<cG0R`@2T})E|Rd-7sDVJev;fM$KHzEq~Si^&Zvv$K7JurZdS;Cq0Zlo%YKQI+_G^!'
    'pBwsJAGR|QUBz)<X0yiy$}>cMwhlVadO>|fjQaBe)xHbyFXA3G7pW}&fqV4d&kzlx0N=btP-x5^_B5VH4N<Kj(zU0B(ESkZF=|mg'
    'fV%}k?B5BDj)+PMRZ+eN9S@aVhUV{Z&!|8H>H%op$2>JbQNGbPpg9T+swfJ2l=(hrQbD<@HmAXII(jnDWI_XWkNFxb0hru80Zac6'
    'G%@gl0h*`aYaJ}jAfzcYr=Y=M-6XmYXdZ^I&qMP=LR`xfl@vu)15r&TR6qvR96;3Eh>(|OxCB~CL^Ow3vb;1}h^zqR?V{8xlnaF*'
    'tO(hIpbaR#jzYyKnu-Esy#EjBnc&MqJ}%@aK&A&$EqRAS7JSWiE1<Yr0lkG62K#Y$GYPQ|czB<G7a@hRjx{?Cv9w&jBwtJ3f-fD$'
    'TL>~`X|J3l)0QGgvT7-UAhVaK7_w%mTt}{7%E==4;!C&TMeuP4t|b$evM6%Hl3qdPE@@O`@=`(~S%)ue3?bu|bOgB_U!rib8DCPU'
    '$xZlDnt_a6DpiuZ@f&fm<YxRvB}HnN^zq!`t99Ioa!{inOO`Yt<R)TCrz1<3a>K~<r5F|2LM$baWY$uIhAdyoh~h4;P)6><m%>!s'
    'F%lBU#HIBr?h+GZWcH0Pij29Tr^xsldV<t1Q6zWB2szn~FRA3*DO4ocgfB(l+`TG7$N_vw7e=mGijk3JpM~kks6~ux&@6zS8jv3$'
    'gn73y%X|!kvSAnrR?g5HJUCnke#P#gLGuVVBaGa20Ak#H6aZ!)vrIsWk%EPZOol3%2X$RVcyjDeemT{+rL&=SOGmpaq<zayv=G|f'
    '(Am%ii{=T~ZU^eMXnweDlW9xGu5S3<73Ti3wZ2~Xp>>m~*`;!SX}@h#U4wZy?0pK|NPEZD+u*R>TiY7CZ`-=1t)m;x?otUqbnMt_'
    '-UT~=y=Tt#bR{$pT|~!SNEWzcJwrnPXFD)(aBy%4K?V2+h$3v%`a^?#qX+vpn(vbF@PuIl*DlI%9Dg4Re;-SFAJcz;ZLnh--p4fW'
    'W6Jlj(0|4f`Gxl})nXV%DlLsj_I6r3&+a|5*C`LPH1cIUCihwQv00T&R^=io(-OzRVROw`G^<T#wCUE{r?S}6dZx7ADObbFG)9|d'
    'ZSk(uj#aXeSxjWsVu)N#98)f;Fp{!Fv!Mx0Xu@Q_wUf=PV>0WU@(|BT_h~+hI4sA__;n0@d^QsL4LRP(eMKLiJrKGn0*|_mLA%(L'
    'fXP*sdmXY^r!xFR#X}VjuQ^u#URdm8hCM9#7<X*yyRF}9{SNr$<UF9`{{wzYr85'
)


def _load_original_tool():
    code = marshal.loads(zlib.decompress(base64.b85decode(_ORIGINAL_CODE)))
    module = types.ModuleType("serial_tool_original")
    module.__file__ = __file__
    exec(code, module.__dict__)
    return module


_original = _load_original_tool()
_OriginalSerialDebugTool = _original.SerialDebugTool


def _port_text(port):
    """下拉框显示 COM 口和设备描述，内部始终保留真实 device。"""
    description = (port.description or "").strip()
    if not description or description == port.device:
        return port.device
    return f"{port.device} ({description})"


def _sync_selected_port(self, _event=None):
    selected = self.cb_port.get()
    device = self._port_display_map.get(selected, selected.split(" (", 1)[0])
    self.var_port.set(device)


def refresh_ports_with_description(self):
    """刷新串口列表，格式：COM13 (USB Serial Port (COM13))。"""
    ports = sorted(list_ports.comports(), key=lambda p: p.device)
    self._port_display_map = {_port_text(port): port.device for port in ports}
    display_values = list(self._port_display_map)
    self.cb_port.configure(values=display_values)

    current_device = self.var_port.get().strip()
    current_display = next(
        (text for text, device in self._port_display_map.items()
         if device == current_device),
        "",
    )
    if not current_display and display_values:
        current_display = display_values[0]
        current_device = self._port_display_map[current_display]
        self.var_port.set(current_device)

    self.cb_port.set(current_display or current_device)


_OriginalSerialDebugTool.refresh_ports = refresh_ports_with_description


class SerialToolFrame(ttk.Frame):
    """将原 SerialDebugTool 嵌入 Notebook，而非创建独立 Tk 窗口。"""

    def __init__(self, parent):
        super().__init__(parent)
        self._serial_closed = False
        self.backend = _OriginalSerialDebugTool(self)
        self.backend.cb_port.configure(textvariable=tk.StringVar())
        self.backend.cb_port.bind(
            "<<ComboboxSelected>>",
            lambda event: _sync_selected_port(self.backend, event),
        )
        self.backend.refresh_ports()
        self.bind("<Destroy>", self._on_destroy, add="+")

    # 原工具面向独立 Tk 根窗口；嵌入后由 APK 主窗口统一管理。
    def title(self, *_args):
        return None

    def geometry(self, *_args):
        return None

    def protocol(self, *_args):
        return None

    def _on_destroy(self, event):
        if event.widget is not self or self._serial_closed:
            return
        self._serial_closed = True
        try:
            self.backend.on_closing()
        except (tk.TclError, RuntimeError):
            pass

# ── 嵌入运行环境修复：固定用户数据目录，后台线程不直接访问 Tk ──
import os
import threading
import time
from contextlib import contextmanager
from tkinter import messagebox

_SERIAL_DATA_DIR = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'APK-Signer-Tool' / 'serial'
_SERIAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
_original.__file__ = str(_SERIAL_DATA_DIR / 'serial_runtime.py')
_config_cwd_lock = threading.Lock()


@contextmanager
def _serial_config_cwd():
    """原程序使用相对配置路径，仅在主线程读写时临时切换目录。"""
    previous = os.getcwd()
    with _config_cwd_lock:
        os.chdir(_SERIAL_DATA_DIR)
        try:
            yield
        finally:
            os.chdir(previous)


def _snapshot_serial_send_options(self):
    self._send_text_snapshot = self.text_send.get('1.0', tk.END).strip()
    self._hex_send_snapshot = bool(self.var_hex_send.get())
    self._flowctrl_snapshot = self.var_flowctrl.get()


def _safe_send_single(self, txt):
    if not self.ser or not self.ser.is_open:
        return False
    try:
        if getattr(self, '_hex_send_snapshot', False):
            data = bytes.fromhex(txt.replace(' ', '').replace(',', ''))
            display_txt = txt
        else:
            send_txt = txt if txt.endswith('\n') else txt.rstrip('\n') + '\r\n'
            data = send_txt.encode('utf-8')
            display_txt = send_txt.strip()
        if getattr(self, '_flowctrl_snapshot', '') != 'RTS-CTS':
            self.ser.setRTS(False)
        written = self.ser.write(data)
        self.ser.flush()
        if written > 0:
            self.root.after(0, lambda text=display_txt: self.log_main(f'[发送] {text}'))
            return True
        return False
    except Exception as exc:
        self.root.after(0, lambda msg=str(exc): self.log_main(f'[发送失败] {msg}'))
        return False


def _safe_send_once(self):
    if threading.current_thread() is threading.main_thread():
        _snapshot_serial_send_options(self)
    if not self.ser or not self.ser.is_open:
        self.root.after(0, lambda: messagebox.showwarning('提示', '请先打开串口'))
        return
    raw = getattr(self, '_send_text_snapshot', '')
    if raw:
        self._send_single(raw)


def _safe_cycle_worker(self):
    while self.cycle_send_running:
        if not self.is_running:
            return
        self.send_once()
        time.sleep(self.cycle_interval / 1000)


def _with_send_snapshot(method):
    def wrapper(self, *args, **kwargs):
        _snapshot_serial_send_options(self)
        return method(self, *args, **kwargs)
    return wrapper


_original_start_send_list = _OriginalSerialDebugTool.start_send_list
_original_toggle_cycle = _OriginalSerialDebugTool.toggle_cycle
_original_save_config = _OriginalSerialDebugTool.save_config
_original_load_config = _OriginalSerialDebugTool.load_config


def _safe_save_config(self):
    with _serial_config_cwd():
        return _original_save_config(self)


def _safe_load_config(self):
    with _serial_config_cwd():
        return _original_load_config(self)


_OriginalSerialDebugTool.start_send_list = _with_send_snapshot(_original_start_send_list)
_OriginalSerialDebugTool.toggle_cycle = _with_send_snapshot(_original_toggle_cycle)
_OriginalSerialDebugTool._send_single = _safe_send_single
_OriginalSerialDebugTool.send_once = _safe_send_once
_OriginalSerialDebugTool._cycle_worker = _safe_cycle_worker
_OriginalSerialDebugTool.save_config = _safe_save_config
_OriginalSerialDebugTool.load_config = _safe_load_config
