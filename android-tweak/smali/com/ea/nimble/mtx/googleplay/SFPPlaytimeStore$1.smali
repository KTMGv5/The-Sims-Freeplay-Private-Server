.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mItems:Ljava/util/List;
.field final mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;

.method constructor <init>(Ljava/util/List;Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;->mItems:Ljava/util/List;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;->mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;
    return-void
.end method

.method public run()V
    .locals 9

    new-instance v0, Ljava/util/HashMap;
    invoke-direct {v0}, Ljava/util/HashMap;-><init>()V
    const/4 v7, 0x0

    :try_start_0
    new-instance v1, Lorg/json/JSONArray;
    invoke-direct {v1}, Lorg/json/JSONArray;-><init>()V
    iget-object v2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;->mItems:Ljava/util/List;
    invoke-interface {v2}, Ljava/util/List;->iterator()Ljava/util/Iterator;
    move-result-object v2

    :goto_sku
    invoke-interface {v2}, Ljava/util/Iterator;->hasNext()Z
    move-result v3
    if-eqz v3, :cond_post_cat
    invoke-interface {v2}, Ljava/util/Iterator;->next()Ljava/lang/Object;
    move-result-object v3
    check-cast v3, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;
    if-eqz v3, :cond_goto_sku
    iget-object v3, v3, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mSku:Ljava/lang/String;
    if-eqz v3, :cond_goto_sku
    invoke-virtual {v1, v3}, Lorg/json/JSONArray;->put(Ljava/lang/Object;)Lorg/json/JSONArray;

    :cond_goto_sku
    goto :goto_sku

    :cond_post_cat
    new-instance v2, Lorg/json/JSONObject;
    invoke-direct {v2}, Lorg/json/JSONObject;-><init>()V
    const-string v3, "token"
    sget-object v4, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;
    invoke-virtual {v2, v3, v4}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    const-string v3, "product_ids"
    invoke-virtual {v2, v3, v1}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    const-string v3, "/private/store/catalog"
    const-string v4, "POST"
    invoke-static {v3, v4, v2}, Lcom/sfp/privateclient/SFPPrivateClient;->httpJson(Ljava/lang/String;Ljava/lang/String;Lorg/json/JSONObject;)Lorg/json/JSONObject;
    move-result-object v1
    if-nez v1, :cond_chk_ok
    new-instance v7, Ljava/lang/Exception;
    const-string v2, "Private server catalog request failed"
    invoke-direct {v7, v2}, Ljava/lang/Exception;-><init>(Ljava/lang/String;)V
    goto :cond_dispatch

    :cond_chk_ok
    const-string v2, "ok"
    const/4 v3, 0x0
    invoke-virtual {v1, v2, v3}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;Z)Z
    move-result v2
    if-nez v2, :cond_parse_prods
    new-instance v7, Ljava/lang/Exception;
    const-string v2, "Private server catalog error"
    invoke-direct {v7, v2}, Ljava/lang/Exception;-><init>(Ljava/lang/String;)V
    goto :cond_dispatch

    :cond_parse_prods
    const-string v2, "products"
    invoke-virtual {v1, v2}, Lorg/json/JSONObject;->optJSONArray(Ljava/lang/String;)Lorg/json/JSONArray;
    move-result-object v1
    if-eqz v1, :cond_apply_items
    invoke-virtual {v1}, Lorg/json/JSONArray;->length()I
    move-result v2
    const/4 v3, 0x0

    :goto_prod
    if-ge v3, v2, :cond_apply_items
    invoke-virtual {v1, v3}, Lorg/json/JSONArray;->optJSONObject(I)Lorg/json/JSONObject;
    move-result-object v4
    if-eqz v4, :cond_next_prod
    const-string v5, "product_id"
    invoke-virtual {v4, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_next_prod
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v6
    if-lez v6, :cond_next_prod
    invoke-virtual {v0, v5, v4}, Ljava/util/HashMap;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    :cond_next_prod
    add-int/lit8 v3, v3, 0x1
    goto :goto_prod
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_cat

    :catch_cat
    move-exception v8
    new-instance v7, Ljava/lang/Exception;
    const-string v1, "Catalog fetch failed"
    invoke-direct {v7, v1, v8}, Ljava/lang/Exception;-><init>(Ljava/lang/String;Ljava/lang/Throwable;)V

    :cond_apply_items
    if-nez v7, :cond_dispatch
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;->mItems:Ljava/util/List;
    invoke-interface {v1}, Ljava/util/List;->iterator()Ljava/util/Iterator;
    move-result-object v1

    :goto_item
    invoke-interface {v1}, Ljava/util/Iterator;->hasNext()Z
    move-result v2
    if-eqz v2, :cond_dispatch
    invoke-interface {v1}, Ljava/util/Iterator;->next()Ljava/lang/Object;
    move-result-object v2
    check-cast v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;
    if-eqz v2, :cond_goto_item

    iget-object v3, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mSku:Ljava/lang/String;
    invoke-virtual {v0, v3}, Ljava/util/HashMap;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v3
    check-cast v3, Lorg/json/JSONObject;

    const/16 v4, 0x32
    if-eqz v3, :cond_set_price
    const-string v5, "points_cost"
    invoke-virtual {v3, v5, v4}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;I)I
    move-result v4

    :cond_set_price
    int-to-float v5, v4
    iput v5, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mPriceDecimal:F
    if-eqz v3, :cond_fmt_pts
    const-string v5, "price_label"
    invoke-virtual {v3, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_fmt_pts
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v6
    if-lez v6, :cond_fmt_pts
    goto :goto_price_lbl

    :cond_fmt_pts
    new-instance v5, Ljava/lang/StringBuilder;
    invoke-direct {v5}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v5, v4}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v6, " PT"
    invoke-virtual {v5, v6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v5}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v5

    :goto_price_lbl
    iput-object v5, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mPriceWithCurrencyAndFormat:Ljava/lang/String;
    const/4 v5, 0x0
    if-nez v4, :cond_not_free
    const/4 v5, 0x1

    :cond_not_free
    iput-boolean v5, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mIsFree:Z

    if-eqz v3, :cond_goto_item
    iget-object v5, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mTitle:Ljava/lang/String;
    if-eqz v5, :cond_fill_title
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v5
    if-nez v5, :cond_chk_desc

    :cond_fill_title
    const-string v5, "title"
    invoke-virtual {v3, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    iput-object v5, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mTitle:Ljava/lang/String;

    :cond_chk_desc
    iget-object v5, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mDescription:Ljava/lang/String;
    if-eqz v5, :cond_fill_desc
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v5
    if-nez v5, :cond_goto_item

    :cond_fill_desc
    const-string v5, "description"
    invoke-virtual {v3, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    iput-object v5, v2, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;->mDescription:Ljava/lang/String;

    :cond_goto_item
    goto :goto_item

    :cond_dispatch
    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;
    new-instance v1, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;
    iget-object v2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;->mItems:Ljava/util/List;
    iget-object v3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;->mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;
    invoke-direct {v1, v2, v3, v7}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;-><init>(Ljava/util/List;Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;Ljava/lang/Exception;)V
    invoke-virtual {v0, v1}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z
    return-void
.end method
