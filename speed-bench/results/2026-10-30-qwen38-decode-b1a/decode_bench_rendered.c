/* Isolated E8 API harness. Root owns compilation and all model/GPU execution.
 * Current opportunistic acceptance is used unchanged. No checkpoint replay,
 * warmup, dump, or reporting cost is hidden inside a decode throughput claim. */
#include "ds4.h"
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <errno.h>

static double clock_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return 1e3*t.tv_sec+1e-6*t.tv_nsec; }
static void fail(const char *s) { fprintf(stderr,"E8 failed: %s\n",s); exit(1); }
static char *read_text(const char *p) { FILE *f=fopen(p,"rb"); if(!f) fail("prompt open"); if(fseek(f,0,SEEK_END)) fail("prompt seek"); long n=ftell(f); if(n<1 || fseek(f,0,SEEK_SET)) fail("prompt size"); char *s=malloc((size_t)n+1); if(!s || fread(s,1,(size_t)n,f)!=(size_t)n) fail("prompt read"); s[n]=0; fclose(f); return s; }
static FILE *fresh(const char *p) { FILE *f=fopen(p,"wbx"); if(!f) fail("output exists or cannot open"); return f; }
static int boundary_sample(ds4_session *s,float *row,int V,const unsigned char *stop,bool ignore,float temp,int topk,float topp,float minp,uint64_t *rng){
 if(!ignore)return ds4_session_sample(s,temp,topk,topp,minp,rng);
 if(ds4_session_copy_logits(s,row,V)!=V)fail("sample logits");for(int i=0;i<V;i++)if(stop[i])row[i]=-INFINITY;return ds4_sample_logits(row,V,temp,topk,topp,minp,rng);
}
static void dump_row(FILE *f,ds4_session *s,float *row,int V) { if(ds4_session_copy_logits(s,row,V)!=V) fail("copy logits"); for(int i=0;i<V;i++) if(!isfinite(row[i])) fail("nonfinite logits"); if(fwrite(row,sizeof(float),(size_t)V,f)!=(size_t)V) fail("logits write"); }
static int compare_row(FILE *f,ds4_session *s,float *row,float *ref,int V,int consumed,double *worst) {
 if(ds4_session_copy_logits(s,row,V)!=V || fseek(f,(long)((uint64_t)consumed*V*sizeof(float)),SEEK_SET)) fail("oracle seek/copy");
 if(fread(ref,sizeof(float),(size_t)V,f)!=(size_t)V) fail("oracle short row");
 int bad=memcmp(row,ref,(size_t)V*sizeof(float))!=0;
 for(int i=0;i<V;i++) { if(!isfinite(row[i])||!isfinite(ref[i])) fail("nonfinite oracle"); double d=fabs((double)row[i]-ref[i]); if(d>*worst)*worst=d; } return bad;
}
int main(int argc,char **argv) {
 /* positional arguments keep the root runner's manifest exact and simple */
 if(argc!=15) { fprintf(stderr,"usage: decode-bench MODEL PROMPT PREFIX GEN plain|mtp TEMP TOP_K TOP_P MIN_P SEED OUT_BASE WARM_GEN keep-eos|ignore-eos ORACLE_ROWS|-\n"); return 2; }
 int prefix=atoi(argv[3]),limit=atoi(argv[4]),warmgen=atoi(argv[12]),topk=atoi(argv[7]);
 bool mtp=!strcmp(argv[5],"mtp"),ignore=!strcmp(argv[13],"ignore-eos");
 float temp=strtof(argv[6],NULL),topp=strtof(argv[8],NULL),minp=strtof(argv[9],NULL); uint64_t seed=strtoull(argv[10],NULL,10);
 if((!mtp&&strcmp(argv[5],"plain")) || (strcmp(argv[13],"keep-eos")&&!ignore) || prefix<1 || prefix>131072 || limit<1 || limit>512 || warmgen<0 || warmgen>512 || temp<0 || !isfinite(temp) || topp<=0 || topp>1 || minp<0 || minp>1 || topk<0) fail("invalid arguments");
 if(strcmp(argv[14],"-") && (temp!=0 || !mtp || !ignore)) fail("oracle comparison requires greedy MTP with ignored EOS");
 const double boot=clock_ms();
 ds4_engine_options o={.model_path=argv[1],.backend=DS4_BACKEND_METAL,.n_threads=1,.context_size=262144,.prefill_chunk=8192,.warm_weights=true,.glm_mtp=mtp,.dspark_exact_sampling=false};
 ds4_engine *e=NULL; if(ds4_engine_open(&e,&o)) fail("engine open"); double opened=clock_ms();
 char *text=read_text(argv[2]); ds4_tokens fixture={0}; ds4_tokenize_rendered_chat(e,text,&fixture); free(text); if(fixture.len<=0) fail("empty token fixture");
 ds4_tokens prompt={.len=prefix,.cap=prefix};prompt.v=malloc((size_t)prefix*sizeof(int));if(!prompt.v)fail("prompt allocation");for(int i=0;i<prefix;i++)prompt.v[i]=fixture.v[i%fixture.len];ds4_tokens_free(&fixture);
 int V=ds4_engine_vocab_size(e),eos=ds4_token_eos(e);float *row=malloc((size_t)V*sizeof(float)),*ref=malloc((size_t)V*sizeof(float));int *ids=malloc((size_t)limit*sizeof(int));if(!row||!ref||!ids)fail("allocation");
 unsigned char *stop=malloc((size_t)V);if(!stop)fail("stop mask allocation");for(int i=0;i<V;i++)stop[i]=ds4_token_is_stop(e,i);
 char err[512]={0}; ds4_session *s=NULL;
 if(warmgen) {
  setenv("DS4_E8_WARMUP_ACTIVE","1",1);if(ds4_session_create(&s,e,262144))fail("warm session");ds4_tokens w=prompt;if(w.len>8192)w.len=8192;
  if(ds4_session_sync(s,&w,err,sizeof(err)))fail(err);int n=0;
  uint64_t warm_rng=seed;while(n<warmgen){int t=boundary_sample(s,row,V,stop,true,0,0,1,0,&warm_rng),a[4],got=1;if(t<0)fail("warm argmax");if(mtp)got=ds4_session_eval_speculative_argmax(s,t,warmgen-n,-1,a,4,err,sizeof(err));else if(ds4_session_eval(s,t,err,sizeof(err)))fail(err);if(got<1)fail(err);n+=got;}
  ds4_session_free(s);s=NULL;unsetenv("DS4_E8_WARMUP_ACTIVE");fprintf(stderr,"E8 warmup complete; fresh measured session\n");
 }
 char path[4096];snprintf(path,sizeof(path),"%s.cycles.jsonl",argv[11]);FILE *cycles=fresh(path);snprintf(path,sizeof(path),"%s.rows.f32",argv[11]);FILE *rows=NULL;
 bool dump=getenv("DS4_E8_DUMP_ROWS")!=NULL;if(dump&&mtp)fail("serial row dump only; candidate compares cycle boundaries against serial rows");if(dump)rows=fresh(path);
 FILE *oracle=strcmp(argv[14],"-")?fopen(argv[14],"rb"):NULL;if(strcmp(argv[14],"-")&&!oracle)fail("oracle open");
 int *reference_ids=NULL,first_token_mismatch=-1;
 if(oracle){
  if(fseek(oracle,0,SEEK_END))fail("oracle size seek");long bytes=ftell(oracle);if(bytes<0||(uint64_t)bytes!=(uint64_t)(limit+1)*V*sizeof(float)||fseek(oracle,0,SEEK_SET))fail("oracle complete byte length mismatch");
  char idpath[4096];size_t plen=strlen(argv[14]);const char *suffix="rows.f32";size_t slen=strlen(suffix);
  if(plen<slen||strcmp(argv[14]+plen-slen,suffix)||plen+4>=sizeof(idpath))fail("oracle path must end rows.f32 with companion tokens.json");
  memcpy(idpath,argv[14],plen-slen);strcpy(idpath+plen-slen,"tokens.json");char *json=read_text(idpath),*cur=json;
  reference_ids=malloc((size_t)limit*sizeof(int));if(!reference_ids)fail("reference ids allocation");
  for(int j=0;j<limit;j++){while(*cur==' '||*cur=='\n'||*cur=='['||*cur==',')cur++;char *end=NULL;long id=strtol(cur,&end,10);if(end==cur||id<0||id>=V)fail("oracle token IDs short/invalid");reference_ids[j]=(int)id;cur=end;}while(*cur==' '||*cur=='\n'||*cur=='\t'||*cur=='\r')cur++;if(*cur++!=']')fail("oracle token count mismatch");while(*cur==' '||*cur=='\n'||*cur=='\t'||*cur=='\r')cur++;if(*cur)fail("oracle trailing token data");free(json);
 }
 double req0=clock_ms(),create0=req0;if(ds4_session_create(&s,e,262144))fail("measured session");double pre0=clock_ms();if(ds4_session_sync(s,&prompt,err,sizeof(err)))fail(err);double pre1=clock_ms();
 /* Oracle I/O belongs to correctness diagnostics, never acceptance rates. */
 int mismatch_rows=0,first_mismatch=-1,same_prefix_rows=oracle?1:0,different_prefix_rows=0,different_prefix_differing_rows=0;double worst=0,different_prefix_worst=0;if(rows)dump_row(rows,s,row,V);if(oracle&&compare_row(oracle,s,row,ref,V,0,&worst)){mismatch_rows++;first_mismatch=0;}
 struct cycle_record {int before,committed,api_returned,internal_stops,pos;double sample,eval;} records[512];
 uint64_t rng=seed;int n=0,ncycles=0,eos_stop=0,api_returned_tokens=0,internal_stop_count=0,internal_eos_count=0;double sample_ms=0,eval_ms=0,first_cycle_ms=0;double gen0=clock_ms();
 while(n<limit) {
  double t0=clock_ms();int token;
  token=boundary_sample(s,row,V,stop,ignore,temp,topk,topp,minp,&rng);
  double t1=clock_ms();sample_ms+=t1-t0;if(token<0)fail("sample token");if(!ignore&&ds4_token_is_stop(e,token)){eos_stop=1;break;}
  int accepted[4]={token,-1,-1,-1};int got;
  if(mtp)got=ds4_session_eval_speculative(s,token,limit-n,ignore?-1:eos,temp,topk,topp,minp,&rng,accepted,4,err,sizeof(err));else {got=1;if(ds4_session_eval(s,token,err,sizeof(err)))fail(err);}
  double t2=clock_ms();if(got<1||got>4||got>limit-n)fail(err[0]?err:"invalid committed cycle");if(!ncycles)first_cycle_ms=t2-t0;eval_ms+=t2-t1;
  int before=n,cycle_stops=0;api_returned_tokens+=got;for(int j=1;j<got;j++)if(ds4_token_is_stop(e,accepted[j])){cycle_stops++;internal_stop_count++;if(accepted[j]==eos)internal_eos_count++;}
  for(int j=0;j<got;j++){if(!ignore&&ds4_token_is_stop(e,accepted[j])){eos_stop=1;break;}ids[n++]=accepted[j];}
  records[ncycles]=(struct cycle_record){before,n-before,got,cycle_stops,ds4_session_pos(s),t1-t0,t2-t1};
  ncycles++;if(rows)dump_row(rows,s,row,V);
  if(oracle){
   for(int j=before;j<n;j++)if(first_token_mismatch<0&&ids[j]!=reference_ids[j])first_token_mismatch=j;
   if(first_token_mismatch<0){same_prefix_rows++;if(compare_row(oracle,s,row,ref,V,n,&worst)){mismatch_rows++;if(first_mismatch<0)first_mismatch=n;}}
   else {different_prefix_rows++;different_prefix_differing_rows+=compare_row(oracle,s,row,ref,V,n,&different_prefix_worst);}
  }if(eos_stop)break;
 }
 double gen1=clock_ms(),req1=gen1;
 for(int j=0;j<ncycles;j++)fprintf(cycles,"{\"cycle\":%d,\"consumed_before\":%d,\"committed\":%d,\"api_returned_tokens\":%d,\"internal_stop_tokens\":%d,\"sample_ms\":%.6f,\"eval_ms\":%.6f,\"pos_after\":%d}\n",j,records[j].before,records[j].committed,records[j].api_returned,records[j].internal_stops,records[j].sample,records[j].eval,records[j].pos);
 snprintf(path,sizeof(path),"%s.tokens.json",argv[11]);FILE *tf=fresh(path);fprintf(tf,"[");for(int i=0;i<n;i++)fprintf(tf,"%s%d",i?",":"",ids[i]);fprintf(tf,"]\n");fclose(tf);
 snprintf(path,sizeof(path),"%s.text",argv[11]);FILE *tx=fresh(path);for(int i=0;i<n;i++){size_t len=0;char *p=ds4_token_text(e,ids[i],&len);if(p){fwrite(p,1,len,tx);free(p);}}fclose(tx);
 snprintf(path,sizeof(path),"%s.result.json",argv[11]);FILE *out=fresh(path);
 bool diagnostic=dump||oracle||getenv("DS4_E8_TRACE");
 fprintf(out,"{\"schema\":1,\"mode\":\"%s\",\"prefix\":%d,\"vocab\":%d,\"requested_tokens\":%d,\"generated_tokens\":%d,\"cycles\":%d,\"api_returned_tokens\":%d,\"internal_stop_tokens\":%d,\"internal_eos_tokens\":%d,\"session_pos_after\":%d,\"oracle_matching_stop_policy_valid\":%s,\"temperature\":%.9g,\"top_k\":%d,\"top_p\":%.9g,\"min_p\":%.9g,\"seed\":%llu,\"ignore_eos\":%s,\"eos_stop\":%s,\"diagnostic\":%s,\"engine_open_ms\":%.6f,\"session_create_ms\":%.6f,\"prefill_ms\":%.6f,\"decode_ms\":%.6f,\"sample_ms\":%.6f,\"eval_ms\":%.6f,\"first_cycle_ms\":%.6f,\"request_ms\":%.6f,\"tokens_per_cycle\":%.6f,\"decode_tps\":%.6f,\"request_generated_tps\":%.6f,\"oracle_token_first_mismatch\":%d,\"oracle_same_prefix_rows\":%d,\"oracle_different_prefix_rows\":%d,\"oracle_different_prefix_differing_rows\":%d,\"oracle_mismatch_rows\":%d,\"oracle_first_mismatch\":%d,\"oracle_max_abs\":%.9g}\n",
 mtp?"mtp":"plain",prefix,V,limit,n,ncycles,api_returned_tokens,internal_stop_count,internal_eos_count,ds4_session_pos(s),oracle?(internal_stop_count?"false":"true"):"null",temp,topk,topp,minp,(unsigned long long)seed,ignore?"true":"false",eos_stop?"true":"false",diagnostic?"true":"false",opened-boot,pre0-create0,pre1-pre0,gen1-gen0,sample_ms,eval_ms,first_cycle_ms,req1-req0,ncycles?(double)n/ncycles:0,(gen1>gen0)?n*1e3/(gen1-gen0):0,(req1>req0)?n*1e3/(req1-req0):0,first_token_mismatch,same_prefix_rows,different_prefix_rows,different_prefix_differing_rows,mismatch_rows,first_mismatch,worst);fclose(out);
 fclose(cycles);if(rows)fclose(rows);if(oracle)fclose(oracle);ds4_session_free(s);ds4_engine_close(e);ds4_tokens_free(&prompt);free(row);free(ref);free(ids);free(reference_ids);free(stop);return 0;
}
