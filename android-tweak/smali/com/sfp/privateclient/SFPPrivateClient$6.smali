.class Lcom/sfp/privateclient/SFPPrivateClient$6;
.super Ljava/lang/Object;
.implements Landroid/view/View$OnClickListener;

.field final mAction:I
.field final mInputA:Landroid/widget/EditText;
.field final mInputB:Landroid/widget/EditText;
.field final mFixedKey:Ljava/lang/String;
.field final mStatusView:Landroid/widget/TextView;

.method constructor <init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    .locals 1

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mAction:I
    iput-object p2, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputA:Landroid/widget/EditText;
    iput-object p3, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputB:Landroid/widget/EditText;
    const/4 v0, 0x0
    iput-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mFixedKey:Ljava/lang/String;
    iput-object p4, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mStatusView:Landroid/widget/TextView;
    return-void
.end method

.method constructor <init>(ILjava/lang/String;Landroid/widget/TextView;)V
    .locals 1

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mAction:I
    const/4 v0, 0x0
    iput-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputA:Landroid/widget/EditText;
    iput-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputB:Landroid/widget/EditText;
    iput-object p2, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mFixedKey:Ljava/lang/String;
    iput-object p3, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mStatusView:Landroid/widget/TextView;
    return-void
.end method

.method public onClick(Landroid/view/View;)V
    .locals 5

    iget v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mAction:I
    iget-object v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mStatusView:Landroid/widget/TextView;

    # Action 9: Dismiss dialog
    const/16 v2, 0x9
    if-ne v0, v2, :cond_chk_signout
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->cancelPendingLogins()V
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->dismissControlPanel()V
    return-void

    :cond_chk_signout
    # Action 7: Reset HUD Pill Position
    const/4 v2, 0x7
    if-ne v0, v2, :cond_chk_eight
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->resetHudPosition()V
    if-eqz v1, :cond_ret_signout
    const v2, 0xff86efac
    invoke-virtual {v1, v2}, Landroid/widget/TextView;->setTextColor(I)V
    new-instance v2, Ljava/lang/StringBuilder;
    const-string v3, "Pill position reset to default.\n"
    invoke-direct {v2, v3}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v3
    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    invoke-virtual {v1, v2}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    return-void

    :cond_chk_eight
    # Action 8: Sign Out
    const/16 v2, 0x8
    if-ne v0, v2, :cond_sync_url
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->clearSession()V
    if-eqz v1, :cond_ret_signout
    const v2, 0xffe2e8f0
    invoke-virtual {v1, v2}, Landroid/widget/TextView;->setTextColor(I)V
    new-instance v2, Ljava/lang/StringBuilder;
    const-string v3, "Signed out. "
    invoke-direct {v2, v3}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v3
    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    invoke-virtual {v1, v2}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_ret_signout
    return-void

    :cond_sync_url
    # Always persist any typed Server URL before running any network action
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->syncServerUrlFromActiveInput()V

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v2
    if-eqz v2, :cond_after_perm
    const/4 v3, 0x1
    invoke-static {v2, v3}, Lcom/sfp/privateclient/SFPPrivateClient;->requestLocalNetworkPermission(Landroid/app/Activity;Z)V

    :cond_after_perm

    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mFixedKey:Ljava/lang/String;
    if-nez v2, :cond_input_b
    const-string v2, ""
    iget-object v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputA:Landroid/widget/EditText;
    if-eqz v3, :cond_input_b
    invoke-virtual {v3}, Landroid/widget/EditText;->getText()Landroid/text/Editable;
    move-result-object v2
    invoke-virtual {v2}, Ljava/lang/Object;->toString()Ljava/lang/String;
    move-result-object v2
    invoke-virtual {v2}, Ljava/lang/String;->trim()Ljava/lang/String;
    move-result-object v2

    :cond_input_b
    const-string v3, ""
    iget-object v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputB:Landroid/widget/EditText;
    if-eqz v4, :cond_validate
    invoke-virtual {v4}, Landroid/widget/EditText;->getText()Landroid/text/Editable;
    move-result-object v3
    invoke-virtual {v3}, Ljava/lang/Object;->toString()Ljava/lang/String;
    move-result-object v3

    :cond_validate
    # Validate non-empty username/password for Sign In (1) / Register (2)
    const/4 v4, 0x1
    if-eq v0, v4, :cond_chk_cred
    const/4 v4, 0x2
    if-ne v0, v4, :cond_chk_redeem_auth

    :cond_chk_cred
    invoke-virtual {v2}, Ljava/lang/String;->length()I
    move-result v4
    if-eqz v4, :cond_need_cred
    invoke-virtual {v3}, Ljava/lang/String;->length()I
    move-result v4
    if-nez v4, :cond_run_act

    :cond_need_cred
    if-eqz v1, :cond_ret_err
    const v4, 0xfffca5a5
    invoke-virtual {v1, v4}, Landroid/widget/TextView;->setTextColor(I)V
    const-string v4, "Enter both username and password."
    invoke-virtual {v1, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_ret_err
    return-void

    :cond_chk_redeem_auth
    const/4 v4, 0x3
    if-ne v0, v4, :cond_run_act
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v4
    if-nez v4, :cond_run_act
    if-eqz v1, :cond_ret_err
    const v4, 0xfffca5a5
    invoke-virtual {v1, v4}, Landroid/widget/TextView;->setTextColor(I)V
    const-string v4, "Sign in first to redeem Playtime rewards."
    invoke-virtual {v1, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    return-void

    :cond_run_act
    if-eqz v1, :cond_dispatch
    const v4, 0xffe2e8f0
    invoke-virtual {v1, v4}, Landroid/widget/TextView;->setTextColor(I)V
    new-instance v4, Ljava/lang/StringBuilder;
    const-string p1, "Connecting to "
    invoke-direct {v4, p1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    sget-object p1, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-virtual {v4, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string p1, "..."
    invoke-virtual {v4, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v4}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v1, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_dispatch
    const/4 v4, 0x0
    invoke-static {v0, v2, v3, v4, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->startAction(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V
    return-void
.end method
