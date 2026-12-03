.class Lcom/sfp/privateclient/SFPPrivateClient$3;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.method constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public run()V
    .locals 8

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v0
    if-nez v0, :cond_act
    return-void

    :cond_act
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHudPill:Landroid/widget/TextView;
    if-nez v1, :cond_text

    :try_start_0
    invoke-virtual {v0}, Landroid/app/Activity;->getWindow()Landroid/view/Window;
    move-result-object v2
    if-nez v2, :cond_win
    return-void

    :cond_win
    invoke-virtual {v2}, Landroid/view/Window;->getDecorView()Landroid/view/View;
    move-result-object v2
    check-cast v2, Landroid/view/ViewGroup;
    if-nez v2, :cond_decor
    return-void

    :cond_decor
    new-instance v1, Landroid/widget/TextView;
    invoke-direct {v1, v0}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V
    const/4 v3, -0x1
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v3, 0x41300000    # 11.0f
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setTextSize(F)V
    sget-object v3, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setTypeface(Landroid/graphics/Typeface;)V
    const/16 v3, 0x16
    const/16 v4, 0xa
    invoke-virtual {v1, v3, v4, v3, v4}, Landroid/widget/TextView;->setPadding(IIII)V

    new-instance v3, Landroid/graphics/drawable/GradientDrawable;
    invoke-direct {v3}, Landroid/graphics/drawable/GradientDrawable;-><init>()V
    const v4, -0x2eefe9de
    invoke-virtual {v3, v4}, Landroid/graphics/drawable/GradientDrawable;->setColor(I)V
    const/high16 v4, 0x41e00000    # 28.0f
    invoke-virtual {v3, v4}, Landroid/graphics/drawable/GradientDrawable;->setCornerRadius(F)V
    const/4 v4, 0x2
    const v5, -0xc74208
    invoke-virtual {v3, v4, v5}, Landroid/graphics/drawable/GradientDrawable;->setStroke(II)V
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V

    new-instance v3, Lcom/sfp/privateclient/SFPPrivateClient$2;
    invoke-direct {v3}, Lcom/sfp/privateclient/SFPPrivateClient$2;-><init>()V
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setOnClickListener(Landroid/view/View$OnClickListener;)V

    new-instance v3, Landroid/widget/FrameLayout$LayoutParams;
    const/4 v4, -0x2
    const/16 v5, 0x35
    invoke-direct {v3, v4, v4, v5}, Landroid/widget/FrameLayout$LayoutParams;-><init>(III)V
    const/4 v4, 0x0
    const/16 v5, 0x24
    invoke-virtual {v3, v4, v5, v5, v4}, Landroid/widget/FrameLayout$LayoutParams;->setMargins(IIII)V

    invoke-virtual {v2, v1, v3}, Landroid/view/ViewGroup;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHudPill:Landroid/widget/TextView;
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    :cond_text
    if-nez v1, :cond_upd
    return-void

    :cond_upd
    invoke-static {}, Landroid/os/SystemClock;->uptimeMillis()J
    move-result-wide v2
    sget-wide v4, Lcom/sfp/privateclient/SFPPrivateClient;->sHudStatusUntilMs:J
    cmp-long v6, v2, v4
    if-gez v6, :cond_idle
    sget-object v6, Lcom/sfp/privateclient/SFPPrivateClient;->sHudStatus:Ljava/lang/String;
    if-eqz v6, :cond_idle
    invoke-virtual {v6}, Ljava/lang/String;->length()I
    move-result v7
    if-lez v7, :cond_idle
    invoke-virtual {v1, v6}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    goto :cond_front

    :cond_idle
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v6
    if-eqz v6, :cond_sign
    new-instance v6, Ljava/lang/StringBuilder;
    const-string v7, "SFP · "
    invoke-direct {v6, v7}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    sget v7, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    invoke-virtual {v6, v7}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v7, " PT"
    invoke-virtual {v6, v7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v6
    invoke-virtual {v1, v6}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    goto :cond_front

    :cond_sign
    const-string v6, "SFP · Sign In"
    invoke-virtual {v1, v6}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_front
    invoke-virtual {v1}, Landroid/widget/TextView;->bringToFront()V

    :catch_0
    return-void
.end method
