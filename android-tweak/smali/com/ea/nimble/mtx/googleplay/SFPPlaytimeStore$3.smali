.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
.field final mSku:Ljava/lang/String;
.field final mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;

.method constructor <init>(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;->mSku:Ljava/lang/String;
    iput-object p3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    return-void
.end method

.method public run()V
    .locals 14

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v0
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;->mSku:Ljava/lang/String;
    iget-object v2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    sget-boolean v3, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z
    if-eqz v3, :cond_chk_act
    const-string v3, "Purchase already in progress."
    invoke-static {v2, v1, v3}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    return-void

    :cond_chk_act
    if-nez v0, :cond_act
    const-string v3, "No active activity"
    invoke-static {v2, v1, v3}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    return-void

    :cond_act
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->ensurePrefsLoaded(Landroid/content/Context;)V
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v3
    if-nez v3, :cond_build_ui
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->showControlPanel(Landroid/app/Activity;)V
    const-string v3, "Sign in to your Private Server account first."
    invoke-static {v2, v1, v3}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    return-void

    :cond_build_ui
    const/4 v3, 0x1
    sput-boolean v3, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z
    iget-object v3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    const/4 v4, 0x0
    if-eqz v3, :cond_no_item
    iget-object v5, v3, Lcom/ea/nimble/mtx/googleplay/GooglePlay;->mCatalogItems:Ljava/util/HashMap;
    if-eqz v5, :cond_no_item
    invoke-virtual {v5, v1}, Ljava/util/HashMap;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v4
    check-cast v4, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;

    :cond_no_item
    move-object v5, v1
    const-string v6, "50 PT"
    if-eqz v4, :cond_got_labels
    iget-object v7, v4, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mTitle:Ljava/lang/String;
    if-eqz v7, :cond_chk_price
    invoke-virtual {v7}, Ljava/lang/String;->length()I
    move-result v8
    if-lez v8, :cond_chk_price
    move-object v5, v7

    :cond_chk_price
    iget-object v7, v4, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mPriceWithCurrencyAndFormat:Ljava/lang/String;
    if-eqz v7, :cond_got_labels
    invoke-virtual {v7}, Ljava/lang/String;->length()I
    move-result v8
    if-lez v8, :cond_got_labels
    move-object v6, v7

    :cond_got_labels
    new-instance v4, Landroid/app/Dialog;
    invoke-direct {v4, v0}, Landroid/app/Dialog;-><init>(Landroid/content/Context;)V
    const/4 v7, 0x1
    invoke-virtual {v4, v7}, Landroid/app/Dialog;->requestWindowFeature(I)Z
    const/4 v8, 0x0
    invoke-virtual {v4, v8}, Landroid/app/Dialog;->setCancelable(Z)V
    invoke-virtual {v4, v8}, Landroid/app/Dialog;->setCanceledOnTouchOutside(Z)V

    new-instance v12, Landroid/widget/LinearLayout;
    invoke-direct {v12, v0}, Landroid/widget/LinearLayout;-><init>(Landroid/content/Context;)V
    invoke-virtual {v12, v7}, Landroid/widget/LinearLayout;->setOrientation(I)V
    const/16 v10, 0x12
    invoke-static {v0, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v10
    invoke-virtual {v12, v10, v10, v10, v10}, Landroid/widget/LinearLayout;->setPadding(IIII)V
    const/16 v10, 0x10
    invoke-static {v0, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v10
    int-to-float v10, v10
    const/4 v11, 0x2
    invoke-static {v0, v11}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v11
    const v7, 0xff0f172a
    const v8, 0xff38bdf8
    invoke-static {v7, v8, v10, v11}, Lcom/sfp/privateclient/SFPPrivateClient;->makeRoundedBg(IIFI)Landroid/graphics/drawable/GradientDrawable;
    move-result-object v7
    invoke-virtual {v12, v7}, Landroid/widget/LinearLayout;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V

    new-instance v7, Landroid/widget/TextView;
    invoke-direct {v7, v0}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V
    const-string v8, "Playtime Store Purchase"
    invoke-virtual {v7, v8}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    const v8, 0xfff8fafc
    invoke-virtual {v7, v8}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v8, 0x41700000    # 15.0f
    invoke-virtual {v7, v8}, Landroid/widget/TextView;->setTextSize(F)V
    sget-object v8, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;
    invoke-virtual {v7, v8}, Landroid/widget/TextView;->setTypeface(Landroid/graphics/Typeface;)V
    invoke-virtual {v12, v7}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    new-instance v7, Landroid/widget/TextView;
    invoke-direct {v7, v0}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V
    invoke-virtual {v7, v5}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    const v5, 0xff38bdf8
    invoke-virtual {v7, v5}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v5, 0x41600000    # 14.0f
    invoke-virtual {v7, v5}, Landroid/widget/TextView;->setTextSize(F)V
    sget-object v5, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;
    invoke-virtual {v7, v5}, Landroid/widget/TextView;->setTypeface(Landroid/graphics/Typeface;)V
    const/4 v5, 0x6
    invoke-static {v0, v5}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v5
    const/4 v8, 0x0
    invoke-virtual {v7, v8, v5, v8, v8}, Landroid/widget/TextView;->setPadding(IIII)V
    invoke-virtual {v12, v7}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    new-instance v5, Landroid/widget/TextView;
    invoke-direct {v5, v0}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V
    new-instance v7, Ljava/lang/StringBuilder;
    const-string v8, "Cost: "
    invoke-direct {v7, v8}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v7, v6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v6, "  \u00b7  Balance: "
    invoke-virtual {v7, v6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget v6, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    invoke-virtual {v7, v6}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v6, " PT"
    invoke-virtual {v7, v6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v7}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v6
    invoke-virtual {v5, v6}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    const v6, 0xffe2e8f0
    invoke-virtual {v5, v6}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v6, 0x41480000    # 12.5f
    invoke-virtual {v5, v6}, Landroid/widget/TextView;->setTextSize(F)V
    const/16 v6, 0xc
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    const/4 v7, 0x4
    invoke-static {v0, v7}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v7
    const/4 v8, 0x0
    invoke-virtual {v5, v8, v7, v8, v6}, Landroid/widget/TextView;->setPadding(IIII)V
    invoke-virtual {v12, v5}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    # Button Row (v5)
    new-instance v5, Landroid/widget/LinearLayout;
    invoke-direct {v5, v0}, Landroid/widget/LinearLayout;-><init>(Landroid/content/Context;)V
    invoke-virtual {v5, v8}, Landroid/widget/LinearLayout;->setOrientation(I)V

    const/16 v6, 0xa
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    int-to-float v6, v6

    # Cancel Button (v13)
    new-instance v13, Landroid/widget/Button;
    invoke-direct {v13, v0}, Landroid/widget/Button;-><init>(Landroid/content/Context;)V
    const-string v7, "Cancel"
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setText(Ljava/lang/CharSequence;)V
    const/4 v7, -0x1
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setTextColor(I)V
    const/high16 v7, 0x41500000    # 13.0f
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setTextSize(F)V
    sget-object v7, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setTypeface(Landroid/graphics/Typeface;)V
    invoke-virtual {v13, v8}, Landroid/widget/Button;->setAllCaps(Z)V
    const v7, 0xff334155
    invoke-static {v7, v8, v6, v8}, Lcom/sfp/privateclient/SFPPrivateClient;->makeRoundedBg(IIFI)Landroid/graphics/drawable/GradientDrawable;
    move-result-object v7
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V

    new-instance v6, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;
    move-object v7, v4
    move-object v8, v3
    move-object v9, v1
    move-object v10, v2
    const/4 v11, 0x0
    invoke-direct/range {v6 .. v11}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;-><init>(Landroid/app/Dialog;Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Z)V
    invoke-virtual {v13, v6}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    new-instance v7, Landroid/widget/LinearLayout$LayoutParams;
    const/4 v8, 0x0
    const/4 v9, -0x2
    const/high16 v10, 0x3f800000    # 1.0f
    invoke-direct {v7, v8, v9, v10}, Landroid/widget/LinearLayout$LayoutParams;-><init>(IIF)V
    invoke-virtual {v5, v13, v7}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    # Buy Button (v13)
    const/16 v6, 0xa
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    int-to-float v6, v6
    new-instance v13, Landroid/widget/Button;
    invoke-direct {v13, v0}, Landroid/widget/Button;-><init>(Landroid/content/Context;)V
    const-string v7, "Buy with PT"
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setText(Ljava/lang/CharSequence;)V
    const/4 v7, -0x1
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setTextColor(I)V
    const/high16 v7, 0x41500000    # 13.0f
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setTextSize(F)V
    sget-object v7, Landroid/graphics/Typeface;->DEFAULT_BOLD:Landroid/graphics/Typeface;
    invoke-virtual {v13, v7}, Landroid/widget/Button;->setTypeface(Landroid/graphics/Typeface;)V
    invoke-virtual {v13, v8}, Landroid/widget/Button;->setAllCaps(Z)V
    const v7, 0xff15803d
    invoke-static {v7, v8, v6, v8}, Lcom/sfp/privateclient/SFPPrivateClient;->makeRoundedBg(IIFI)Landroid/graphics/drawable/GradientDrawable;
    move-result-object v6
    invoke-virtual {v13, v6}, Landroid/widget/Button;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V

    new-instance v6, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;
    move-object v7, v4
    move-object v8, v3
    move-object v9, v1
    move-object v10, v2
    const/4 v11, 0x1
    invoke-direct/range {v6 .. v11}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;-><init>(Landroid/app/Dialog;Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Z)V
    invoke-virtual {v13, v6}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    new-instance v7, Landroid/widget/LinearLayout$LayoutParams;
    const/4 v8, 0x0
    const/4 v9, -0x2
    const/high16 v10, 0x3f800000    # 1.0f
    invoke-direct {v7, v8, v9, v10}, Landroid/widget/LinearLayout$LayoutParams;-><init>(IIF)V
    const/16 v6, 0xa
    invoke-static {v0, v6}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v6
    invoke-virtual {v7, v6, v8, v8, v8}, Landroid/widget/LinearLayout$LayoutParams;->setMargins(IIII)V
    invoke-virtual {v5, v13, v7}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    invoke-virtual {v12, v5}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    invoke-virtual {v0}, Landroid/app/Activity;->isFinishing()Z
    move-result v6
    if-eqz v6, :cond_try_dlg
    const/4 v6, 0x0
    sput-boolean v6, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z
    const-string v6, "Activity finishing"
    invoke-static {v2, v1, v6}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    return-void

    :cond_try_dlg
    invoke-virtual {v4, v12}, Landroid/app/Dialog;->setContentView(Landroid/view/View;)V
    new-instance v6, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$7;
    invoke-direct {v6, v2, v1}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$7;-><init>(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;)V
    invoke-virtual {v4, v6}, Landroid/app/Dialog;->setOnDismissListener(Landroid/content/DialogInterface$OnDismissListener;)V
    :try_start_dlg
    invoke-virtual {v4}, Landroid/app/Dialog;->show()V
    :try_end_dlg
    .catch Ljava/lang/Throwable; {:try_start_dlg .. :try_end_dlg} :catch_dlg

    goto :cond_after_show

    :catch_dlg
    const/4 v6, 0x0
    sput-boolean v6, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z
    const-string v6, "Unable to show confirmation dialog"
    invoke-static {v2, v1, v6}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    return-void

    :cond_after_show

    invoke-virtual {v4}, Landroid/app/Dialog;->getWindow()Landroid/view/Window;
    move-result-object v1
    if-eqz v1, :cond_done
    new-instance v2, Landroid/graphics/drawable/ColorDrawable;
    const/4 v6, 0x0
    invoke-direct {v2, v6}, Landroid/graphics/drawable/ColorDrawable;-><init>(I)V
    invoke-virtual {v1, v2}, Landroid/view/Window;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V
    invoke-virtual {v0}, Landroid/app/Activity;->getResources()Landroid/content/res/Resources;
    move-result-object v2
    invoke-virtual {v2}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;
    move-result-object v2
    iget v2, v2, Landroid/util/DisplayMetrics;->widthPixels:I
    int-to-float v2, v2
    const v3, 0x3f6147ae    # 0.88f
    mul-float/2addr v2, v3
    float-to-int v2, v2
    const/16 v3, 0x168
    invoke-static {v0, v3}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v3
    if-le v2, v3, :cond_set_win
    move v2, v3

    :cond_set_win
    const/4 v3, -0x2
    invoke-virtual {v1, v2, v3}, Landroid/view/Window;->setLayout(II)V

    :cond_done
    return-void
.end method
