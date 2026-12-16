# Gift4Card Dashboard — إصدار مطوّر

لوحة محلية تعمل على Android عبر Termux، ويمكن نقلها لاحقاً إلى استضافة تدعم Python/Flask.

## 1) التثبيت لأول مرة على Termux

انسخ الأوامر التالية كما هي:

```bash
pkg update -y && pkg upgrade -y
pkg install python tmux -y
python -m pip install --upgrade pip
mkdir -p ~/Gift4Card
```

ضع مجلد المشروع `Gift4Card_Dashboard` داخل `~/Gift4Card`، ثم نفّذ:

```bash
cd ~/Gift4Card/Gift4Card_Dashboard
pip install -r requirements.txt
```

## 2) تشغيل اللوحة بالخلفية

```bash
termux-wake-lock
tmux new-session -d -s gift4card 'cd ~/Gift4Card/Gift4Card_Dashboard && python -u app.py'
```

ثم افتح المتصفح على:

`http://127.0.0.1:5000`

الخادم سيبقى يعمل داخل جلسة tmux عند الانتقال من Termux إلى المتصفح. لا تغلق جلسة Termux بالقوة ولا تستخدم Android لإيقاف التطبيق من إعدادات البطارية.

## 3) أوامر التحكم بالخادم

عرض الجلسة:

```bash
tmux attach -t gift4card
```

الخروج من الجلسة مع إبقاء الخادم يعمل: اضغط `Ctrl + B` ثم `D`.

إيقاف الخادم: ادخل الجلسة ثم اضغط `Ctrl + C`، أو نفّذ:

```bash
tmux kill-session -t gift4card
termux-wake-unlock
```

إعادة تشغيل الخادم:

```bash
tmux kill-session -t gift4card 2>/dev/null
tmux new-session -d -s gift4card 'cd ~/Gift4Card/Gift4Card_Dashboard && python -u app.py'
```

## 4) ما الجديد في هذا الإصدار؟

- زر **مسح النتائج** يلغي الفحص الجاري إن وجد، ويمسح النتائج والعدادات والتقدم، ويعيد اللوحة إلى حالة الاستعداد لفحص جديد.
- المنتجات غير المتوفرة تظهر بعبارة **غير متوفر** باللون الأحمر، مع بقاء السعر ظاهراً.
- عند العودة إلى صفحة اللوحة، تستعيد النتائج والحالة الحالية من الخادم، وتعاود متابعة التحديثات إذا كان الفحص مستمراً.
- يعمل الفحص داخل خادم Python، وليس داخل صفحة المتصفح؛ لذلك لا يتوقف لمجرد مغادرة الصفحة ما دام Termux والخادم يعملان.
- ألوان الواجهة ذهبية وسوداء.

## 5) ملاحظات مهمة

- نقاط API المستخدمة:
  - `/api/category/all?home=yes&lang=ar`
  - `/api/category/products/{id}?lang=ar`
- الفحص الحالي يتبع الأقسام الرئيسية والفرعية ويحتفظ بالمنتجات غير المتوفرة.
- `termux-wake-lock` يساعد على منع نوم المعالج، لكنه لا يمنع أندرويد من إيقاف Termux إذا فرض النظام ذلك بسبب إعدادات البطارية أو الذاكرة.
- لا تجعل اللوحة متاحة للعامة دون إضافة تسجيل دخول وHTTPS وحماية مناسبة.
- للنشر لاحقاً استخدم خادماً إنتاجياً مثل Gunicorn بدلاً من خادم Flask التطويري.
