.class Lcom/sfp/privateclient/SFPPrivateClient$6;
.super Ljava/lang/Object;
.implements Landroid/view/View$OnClickListener;

.field final mAction:I
.field final mInputA:Landroid/widget/EditText;
.field final mInputB:Landroid/widget/EditText;
.field final mStatusView:Landroid/widget/TextView;

.method constructor <init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mAction:I
    iput-object p2, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputA:Landroid/widget/EditText;
    iput-object p3, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputB:Landroid/widget/EditText;
    iput-object p4, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mStatusView:Landroid/widget/TextView;
    return-void
.end method

.method public onClick(Landroid/view/View;)V
    .locals 5

    iget v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mAction:I
    iget-object v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mStatusView:Landroid/widget/TextView;

    # Action 0: Save Server URL
    if-nez v0, :cond_chk_signout
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$6;->mInputA:Landroid/widget/EditText;
    invoke-virtual {v2}, Landroid/widget/EditText;->getText()Landroid/text/Editable;
    move-result-object v2
    invoke-virtual {v2}, Ljava/lang/Object;->toString()Ljava/lang/String;
    move-result-object v2
    invoke-static {v2}, Lcom/sfp/privateclient/SFPPrivateClient;->normalizeServerUrl(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v2
    sput-object v2, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v3
    if-eqz v3, :cond_set_srv_msg
    invoke-static {v3}, Lcom/sfp/privateclient/SFPPrivateClient;->persistPrefs(Landroid/content/Context;)V

    :cond_set_srv_msg
    if-eqz v1, :cond_test_refresh
    new-instance v3, Ljava/lang/StringBuilder;
    const-string v4, "Server URL saved: "
    invoke-direct {v3, v4}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v3, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v3}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    invoke-virtual {v1, v2}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_test_refresh
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v2
    if-eqz v2, :cond_ret
    const/4 v2, 0x5
    const/4 v3, 0x0
    invoke-static {v2, v3, v3, v3, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->startAction(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V

    :cond_ret
    return-void

    :cond_chk_signout
    const/16 v2, 0x8
    if-ne v0, v2, :cond_input_a
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->clearSession()V
    if-eqz v1, :cond_ret2
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v2
    invoke-virtual {v1, v2}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_ret2
    return-void

    :cond_input_a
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
    if-eqz v4, :cond_run_act
    invoke-virtual {v4}, Landroid/widget/EditText;->getText()Landroid/text/Editable;
    move-result-object v3
    invoke-virtual {v3}, Ljava/lang/Object;->toString()Ljava/lang/String;
    move-result-object v3

    :cond_run_act
    if-eqz v1, :cond_dispatch
    const-string v4, "Working..."
    invoke-virtual {v1, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_dispatch
    const/4 v4, 0x0
    invoke-static {v0, v2, v3, v4, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->startAction(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V
    return-void
.end method
