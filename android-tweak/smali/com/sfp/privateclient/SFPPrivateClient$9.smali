.class Lcom/sfp/privateclient/SFPPrivateClient$9;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mTitle:Ljava/lang/String;
.field final mBody:Ljava/lang/String;

.method constructor <init>(Ljava/lang/String;Ljava/lang/String;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$9;->mTitle:Ljava/lang/String;
    iput-object p2, p0, Lcom/sfp/privateclient/SFPPrivateClient$9;->mBody:Ljava/lang/String;
    return-void
.end method

.method public run()V
    .locals 10

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v0
    if-nez v0, :cond_check_fin
    return-void

    :cond_check_fin
    invoke-virtual {v0}, Landroid/app/Activity;->isFinishing()Z
    move-result v1
    if-eqz v1, :cond_build
    return-void

    :cond_build
    # Outer dark slate card (v1)
    new-instance v1, Landroid/widget/LinearLayout;
    invoke-direct {v1, v0}, Landroid/widget/LinearLayout;-><init>(Landroid/content/Context;)V
    const/4 v2, 0x1
    invoke-virtual {v1, v2}, Landroid/widget/LinearLayout;->setOrientation(I)V
    const/16 v3, 0x12
    invoke-static {v0, v3}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v3
    invoke-virtual {v1, v3, v3, v3, v3}, Landroid/widget/LinearLayout;->setPadding(IIII)V

    const/4 v4, 0x2
    invoke-static {v0, v4}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v4
    const v5, 0xff0f172a
    const v6, 0xff38bdf8
    int-to-float v3, v3
    invoke-static {v5, v6, v3, v4}, Lcom/sfp/privateclient/SFPPrivateClient;->makeRoundedBg(IIFI)Landroid/graphics/drawable/GradientDrawable;
    move-result-object v3
    invoke-virtual {v1, v3}, Landroid/widget/LinearLayout;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V

    # Title TextView (v3)
    new-instance v3, Landroid/widget/TextView;
    invoke-direct {v3, v0}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V
    iget-object v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$9;->mTitle:Ljava/lang/String;
    if-eqz v4, :cond_default_title
    invoke-virtual {v4}, Ljava/lang/String;->length()I
    move-result v5
    if-nez v5, :cond_set_title

    :cond_default_title
    const-string v4, "Server Announcement"

    :cond_set_title
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    const v4, 0xff38bdf8
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v4, 0x41880000    # 17.0f
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setTextSize(F)V
    sget-object v4, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setTypeface(Landroid/graphics/Typeface;)V
    const/4 v4, 0x0
    const/16 v5, 0xa
    invoke-static {v0, v5}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v5
    invoke-virtual {v3, v4, v4, v4, v5}, Landroid/widget/TextView;->setPadding(IIII)V
    invoke-virtual {v1, v3}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    # ScrollView (v3) + Body TextView (v4)
    new-instance v3, Landroid/widget/ScrollView;
    invoke-direct {v3, v0}, Landroid/widget/ScrollView;-><init>(Landroid/content/Context;)V
    new-instance v4, Landroid/widget/TextView;
    invoke-direct {v4, v0}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V
    iget-object v6, p0, Lcom/sfp/privateclient/SFPPrivateClient$9;->mBody:Ljava/lang/String;
    invoke-virtual {v4, v6}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    const v6, 0xffe2e8f0
    invoke-virtual {v4, v6}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v6, 0x41600000    # 14.0f
    invoke-virtual {v4, v6}, Landroid/widget/TextView;->setTextSize(F)V
    invoke-virtual {v3, v4}, Landroid/widget/ScrollView;->addView(Landroid/view/View;)V

    new-instance v4, Landroid/widget/LinearLayout$LayoutParams;
    const/4 v6, -0x1
    const/4 v7, -0x2
    invoke-direct {v4, v6, v7}, Landroid/widget/LinearLayout$LayoutParams;-><init>(II)V
    const/16 v8, 0xe
    invoke-static {v0, v8}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v8
    const/4 v9, 0x0
    invoke-virtual {v4, v9, v9, v9, v8}, Landroid/widget/LinearLayout$LayoutParams;->setMargins(IIII)V
    const/high16 v8, 0x3f800000    # 1.0f
    iput v8, v4, Landroid/widget/LinearLayout$LayoutParams;->weight:F
    invoke-virtual {v1, v3, v4}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    # Dialog instance (v3)
    new-instance v3, Landroid/app/Dialog;
    invoke-direct {v3, v0}, Landroid/app/Dialog;-><init>(Landroid/content/Context;)V
    invoke-virtual {v3, v2}, Landroid/app/Dialog;->requestWindowFeature(I)Z

    # OK Button (v4)
    const-string v4, "OK"
    const v5, 0xff0284c7
    invoke-static {v0, v4, v5}, Lcom/sfp/privateclient/SFPPrivateClient;->makePillButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    move-result-object v4
    new-instance v5, Lcom/sfp/privateclient/SFPPrivateClient$10;
    invoke-direct {v5, v3}, Lcom/sfp/privateclient/SFPPrivateClient$10;-><init>(Landroid/app/Dialog;)V
    invoke-virtual {v4, v5}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    new-instance v5, Landroid/widget/LinearLayout$LayoutParams;
    invoke-direct {v5, v6, v7}, Landroid/widget/LinearLayout$LayoutParams;-><init>(II)V
    invoke-virtual {v1, v4, v5}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    invoke-virtual {v3, v1}, Landroid/app/Dialog;->setContentView(Landroid/view/View;)V
    invoke-virtual {v3, v2}, Landroid/app/Dialog;->setCanceledOnTouchOutside(Z)V

    :try_start_show
    invoke-virtual {v3}, Landroid/app/Dialog;->show()V
    :try_end_show
    .catch Ljava/lang/Throwable; {:try_start_show .. :try_end_show} :catch_show

    invoke-virtual {v3}, Landroid/app/Dialog;->getWindow()Landroid/view/Window;
    move-result-object v1
    if-eqz v1, :cond_done
    new-instance v2, Landroid/graphics/drawable/ColorDrawable;
    invoke-direct {v2, v9}, Landroid/graphics/drawable/ColorDrawable;-><init>(I)V
    invoke-virtual {v1, v2}, Landroid/view/Window;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V
    invoke-virtual {v0}, Landroid/app/Activity;->getResources()Landroid/content/res/Resources;
    move-result-object v2
    invoke-virtual {v2}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;
    move-result-object v2
    iget v2, v2, Landroid/util/DisplayMetrics;->widthPixels:I
    int-to-float v2, v2
    const v3, 0x3f59999a    # 0.85f
    mul-float/2addr v2, v3
    float-to-int v2, v2
    const/16 v3, 0x1b8
    invoke-static {v0, v3}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v0
    if-le v2, v0, :cond_set_layout
    move v2, v0

    :cond_set_layout
    invoke-virtual {v1, v2, v7}, Landroid/view/Window;->setLayout(II)V

    :catch_show
    :cond_done
    return-void
.end method
