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
    invoke-virtual {v0}, Landroid/app/Activity;->isFinishing()Z
    move-result v1
    if-eqz v1, :cond_alive
    return-void

    :cond_alive
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHudPill:Landroid/widget/TextView;
    if-eqz v1, :cond_create_hud
    invoke-virtual {v1}, Landroid/widget/TextView;->getContext()Landroid/content/Context;
    move-result-object v2
    if-eq v2, v0, :cond_text
    const/4 v1, 0x0
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHudPill:Landroid/widget/TextView;

    :cond_create_hud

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
    const v3, 0xfff8fafc
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v3, 0x41380000    # 11.5f
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setTextSize(F)V
    sget-object v3, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setTypeface(Landroid/graphics/Typeface;)V

    const/16 v3, 0xc
    invoke-static {v0, v3}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v3
    const/4 v4, 0x5
    invoke-static {v0, v4}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v4
    invoke-virtual {v1, v3, v4, v3, v4}, Landroid/widget/TextView;->setPadding(IIII)V

    const/16 v3, 0x12
    invoke-static {v0, v3}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v3
    int-to-float v3, v3
    const/4 v4, 0x2
    invoke-static {v0, v4}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v4
    const/4 v5, 0x1
    if-ge v4, v5, :cond_stroke
    move v4, v5

    :cond_stroke
    const v5, 0xd90f172a
    const v6, 0xff38bdf8
    invoke-static {v5, v6, v3, v4}, Lcom/sfp/privateclient/SFPPrivateClient;->makeRoundedBg(IIFI)Landroid/graphics/drawable/GradientDrawable;
    move-result-object v3
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V

    new-instance v3, Lcom/sfp/privateclient/SFPPrivateClient$2;
    invoke-direct {v3}, Lcom/sfp/privateclient/SFPPrivateClient$2;-><init>()V
    invoke-virtual {v1, v3}, Landroid/widget/TextView;->setOnTouchListener(Landroid/view/View$OnTouchListener;)V

    new-instance v3, Landroid/widget/FrameLayout$LayoutParams;
    const/4 v4, -0x2
    const/16 v5, 0x33
    invoke-direct {v3, v4, v4, v5}, Landroid/widget/FrameLayout$LayoutParams;-><init>(III)V

    invoke-virtual {v0}, Landroid/app/Activity;->getResources()Landroid/content/res/Resources;
    move-result-object v4
    invoke-virtual {v4}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;
    move-result-object v4
    iget v5, v4, Landroid/util/DisplayMetrics;->widthPixels:I
    iget v4, v4, Landroid/util/DisplayMetrics;->heightPixels:I

    sget v6, Lcom/sfp/privateclient/SFPPrivateClient;->sHudX:F
    const/4 v7, 0x0
    cmpl-float v7, v6, v7
    if-ltz v7, :cond_default_pos
    sget v6, Lcom/sfp/privateclient/SFPPrivateClient;->sHudY:F
    const/4 v7, 0x0
    cmpl-float v7, v6, v7
    if-ltz v7, :cond_default_pos

    const/4 v6, 0x4
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    const/16 v7, 0x60
    invoke-static {v0, v7}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v7
    sub-int/2addr v5, v7
    if-ge v5, v6, :cond_max_w_ok
    move v5, v6

    :cond_max_w_ok
    sget v7, Lcom/sfp/privateclient/SFPPrivateClient;->sHudX:F
    int-to-float v6, v6
    int-to-float v5, v5
    cmpg-float v6, v7, v6
    if-gez v6, :cond_x_hi
    const/4 v6, 0x4
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    int-to-float v7, v6
    goto :goto_x_done

    :cond_x_hi
    cmpl-float v6, v7, v5
    if-lez v6, :cond_x_done
    move v7, v5

    :cond_x_done
    :goto_x_done
    invoke-virtual {v1, v7}, Landroid/widget/TextView;->setX(F)V

    const/4 v6, 0x4
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    const/16 v7, 0x24
    invoke-static {v0, v7}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v7
    sub-int/2addr v4, v7
    if-ge v4, v6, :cond_max_h_ok
    move v4, v6

    :cond_max_h_ok
    sget v7, Lcom/sfp/privateclient/SFPPrivateClient;->sHudY:F
    int-to-float v6, v6
    int-to-float v4, v4
    cmpg-float v6, v7, v6
    if-gez v6, :cond_y_hi
    const/4 v6, 0x4
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    int-to-float v7, v6
    goto :goto_pos_done

    :cond_y_hi
    cmpl-float v6, v7, v4
    if-lez v6, :cond_y_done
    move v7, v4

    :cond_y_done
    :goto_pos_done
    invoke-virtual {v1, v7}, Landroid/widget/TextView;->setY(F)V
    goto :goto_add_hud

    :cond_default_pos
    div-int/lit8 v5, v5, 0x2
    const/16 v6, 0x34
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    sub-int/2addr v5, v6
    if-gez v5, :cond_def_x
    const/4 v5, 0x4
    invoke-static {v0, v5}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v5

    :cond_def_x
    int-to-float v5, v5
    invoke-virtual {v1, v5}, Landroid/widget/TextView;->setX(F)V
    const/16 v5, 0x8
    invoke-static {v0, v5}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v5
    int-to-float v5, v5
    invoke-virtual {v1, v5}, Landroid/widget/TextView;->setY(F)V

    :goto_add_hud
    invoke-virtual {v2, v1, v3}, Landroid/view/ViewGroup;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHudPill:Landroid/widget/TextView;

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
    const-string v7, "SFP \u00b7 "
    invoke-direct {v6, v7}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    sget v7, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    invoke-virtual {v6, v7}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v7, " PT"
    invoke-virtual {v6, v7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v6
    invoke-virtual {v1, v6}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    goto :goto_front

    :cond_sign
    const-string v6, "SFP \u00b7 Sign In"
    invoke-virtual {v1, v6}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_front
    :goto_front
    invoke-virtual {v1}, Landroid/widget/TextView;->bringToFront()V
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    :catch_0
    return-void
.end method
