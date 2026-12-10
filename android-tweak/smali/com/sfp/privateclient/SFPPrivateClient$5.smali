.class Lcom/sfp/privateclient/SFPPrivateClient$5;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mAction:I
.field final mJson:Lorg/json/JSONObject;
.field final mStatusView:Landroid/widget/TextView;
.field final mWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
.field final mCallback:J
.field final mFbWorker:Lcom/firemonkeys/cloudcellapi/FacebookWorker;
.field final mUserObj:J

.method constructor <init>(ILorg/json/JSONObject;Landroid/widget/TextView;Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;JLcom/firemonkeys/cloudcellapi/FacebookWorker;J)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mAction:I
    iput-object p2, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mJson:Lorg/json/JSONObject;
    iput-object p3, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mStatusView:Landroid/widget/TextView;
    iput-object p4, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    iput-wide p5, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mCallback:J
    iput-object p7, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mFbWorker:Lcom/firemonkeys/cloudcellapi/FacebookWorker;
    iput-wide p8, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mUserObj:J
    return-void
.end method

.method public run()V
    .locals 14

    iget v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mAction:I
    iget-object v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mJson:Lorg/json/JSONObject;

    # Action 6 (GooglePlayWorker) and Action 7 (FacebookWorker): LoadFriendVector callback
    const/4 v2, 0x6
    if-eq v0, v2, :cond_friends_cb
    const/4 v2, 0x7
    if-ne v0, v2, :cond_not_friends

    :cond_friends_cb
    const/4 v2, 0x6
    if-ne v0, v2, :cond_chk_fb_worker
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    if-eqz v2, :cond_ret_early
    goto :goto_parse_friends

    :cond_chk_fb_worker
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mFbWorker:Lcom/firemonkeys/cloudcellapi/FacebookWorker;
    if-nez v2, :cond_parse_friends
    return-void

    :cond_parse_friends
    :goto_parse_friends
    const/4 v3, 0x0
    if-eqz v1, :cond_empty_friends
    const-string v4, "friends"
    invoke-virtual {v1, v4}, Lorg/json/JSONObject;->optJSONArray(Ljava/lang/String;)Lorg/json/JSONArray;
    move-result-object v4
    if-eqz v4, :cond_empty_friends

    invoke-virtual {v4}, Lorg/json/JSONArray;->length()I
    move-result v5
    sput v5, Lcom/sfp/privateclient/SFPPrivateClient;->sFriendCount:I
    new-array v6, v5, [Ljava/lang/String;
    new-array v7, v5, [Ljava/lang/String;
    const/4 v8, 0x0

    :goto_loop
    if-ge v8, v5, :cond_friends_ok
    const-string v9, ""
    aput-object v9, v6, v8
    aput-object v9, v7, v8
    invoke-virtual {v4, v8}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;
    move-result-object v3
    if-eqz v3, :cond_next_f
    const-string v9, "gc_player_id"
    invoke-virtual {v3, v9}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v9
    aput-object v9, v6, v8
    const-string v9, "display_name"
    invoke-virtual {v3, v9}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v9
    aput-object v9, v7, v8

    :cond_next_f
    add-int/lit8 v8, v8, 0x1
    goto :goto_loop

    :cond_friends_ok
    const/4 v3, 0x1
    goto :goto_dispatch_friends

    :cond_empty_friends
    const/4 v3, 0x0
    new-array v6, v3, [Ljava/lang/String;
    new-array v7, v3, [Ljava/lang/String;

    :cond_dispatch_friends
    :goto_dispatch_friends
    move-object v4, v6
    move-object v5, v7
    const/4 v8, 0x7
    if-ne v0, v8, :cond_gp_friends
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mFbWorker:Lcom/firemonkeys/cloudcellapi/FacebookWorker;
    iget-wide v6, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mCallback:J
    iget-wide v8, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mUserObj:J
    invoke-virtual/range {v2 .. v9}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokeLoadFriendVector(Z[Ljava/lang/String;[Ljava/lang/String;JJ)V
    return-void

    :cond_gp_friends
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    iget-wide v6, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mCallback:J
    invoke-virtual/range {v2 .. v7}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->sfpInvokeLoadFriendVector(Z[Ljava/lang/String;[Ljava/lang/String;J)V

    :cond_ret_early
    return-void

    :cond_not_friends
    const/4 v2, 0x0
    if-eqz v1, :cond_no_json
    const-string v3, "ok"
    invoke-virtual {v1, v3, v2}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;Z)Z
    move-result v2

    :cond_no_json
    if-eqz v2, :cond_err_msg

    invoke-static {v1}, Lcom/sfp/privateclient/SFPPrivateClient;->applyAccountJson(Lorg/json/JSONObject;)V

    const/4 v3, 0x1
    if-eq v0, v3, :cond_login_ok
    const/4 v3, 0x2
    if-ne v0, v3, :cond_chk_status_view

    :cond_login_ok
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->notifyPendingLoginSuccess()V
    new-instance v3, Lcom/sfp/privateclient/SFPPrivateClient$4;
    const/4 v4, 0x5
    const/4 v5, 0x0
    const/4 v6, 0x0
    const/4 v7, 0x0
    iget-object v8, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mStatusView:Landroid/widget/TextView;
    invoke-direct/range {v3 .. v8}, Lcom/sfp/privateclient/SFPPrivateClient$4;-><init>(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V
    new-instance v4, Ljava/lang/Thread;
    invoke-direct {v4, v3}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;)V
    invoke-virtual {v4}, Ljava/lang/Thread;->start()V

    :cond_chk_status_view
    iget-object v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mStatusView:Landroid/widget/TextView;
    if-eqz v3, :cond_done
    const v4, 0xff86efac
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setTextColor(I)V

    # Action 3: Playtime reward redeemed
    const/4 v4, 0x3
    if-ne v0, v4, :cond_chk_conn
    const-string v4, "title"
    invoke-virtual {v1, v4}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v4
    const-string v5, "cost"
    invoke-virtual {v1, v5}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;)I
    move-result v5
    new-instance v6, Ljava/lang/StringBuilder;
    const-string v7, "Redeemed "
    invoke-direct {v6, v7}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v6, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v4, " (-"
    invoke-virtual {v6, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6, v5}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v4, " PT)! Gift queued \u2014 reopen app or open Store to claim.\n"
    invoke-virtual {v6, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v6, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    return-void

    :cond_chk_conn
    # Action 0 / 5 when not logged in -> show server connection OK
    if-eqz v0, :cond_maybe_conn
    const/4 v4, 0x5
    if-ne v0, v4, :cond_chk_signin_msg

    :cond_maybe_conn
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v4
    if-nez v4, :cond_chk_msg
    new-instance v4, Ljava/lang/StringBuilder;
    const-string v5, "Connected to "
    invoke-direct {v4, v5}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    sget-object v5, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-virtual {v4, v5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v5, " ("
    invoke-virtual {v4, v5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget v5, Lcom/sfp/privateclient/SFPPrivateClient;->sFriendCount:I
    invoke-virtual {v4, v5}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v5, " players registered)"
    invoke-virtual {v4, v5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v4}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    return-void

    :cond_chk_signin_msg
    const/4 v4, 0x1
    if-eq v0, v4, :cond_signin_banner
    const/4 v4, 0x2
    if-ne v0, v4, :cond_chk_msg

    :cond_signin_banner
    new-instance v4, Ljava/lang/StringBuilder;
    const-string v5, "Signed in! "
    invoke-direct {v4, v5}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v5
    invoke-virtual {v4, v5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v4}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    return-void

    :cond_chk_msg
    const-string v4, "message"
    invoke-virtual {v1, v4}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v4
    if-eqz v4, :cond_summary
    invoke-virtual {v4}, Ljava/lang/String;->length()I
    move-result v5
    if-lez v5, :cond_summary
    new-instance v5, Ljava/lang/StringBuilder;
    invoke-direct {v5}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v5, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v4, "\n"
    invoke-virtual {v5, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v5, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v5}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    return-void

    :cond_summary
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v4
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    return-void

    :cond_err_msg
    iget-object v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$5;->mStatusView:Landroid/widget/TextView;
    if-eqz v3, :cond_done
    const v4, 0xfffca5a5
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setTextColor(I)V

    const-string v4, "Request failed \u2014 check Server URL"
    if-eqz v1, :cond_set_err

    const-string v5, "message"
    invoke-virtual {v1, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_try_err
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v6
    if-lez v6, :cond_try_err
    move-object v4, v5
    goto :goto_set_err

    :cond_try_err
    const-string v5, "error"
    invoke-virtual {v1, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_try_detail
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v6
    if-lez v6, :cond_try_detail
    move-object v4, v5
    goto :goto_set_err

    :cond_try_detail
    const-string v5, "detail"
    invoke-virtual {v1, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_set_err
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v6
    if-lez v6, :cond_set_err
    move-object v4, v5

    :cond_set_err
    :goto_set_err
    invoke-virtual {v3, v4}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    :cond_done
    return-void
.end method
